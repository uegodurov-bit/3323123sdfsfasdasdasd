import colorsys
import json
import os
import threading
import urllib.error
import urllib.request
from kivy.animation import Animation
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Ellipse, Line, RoundedRectangle
from kivy.metrics import dp
from kivy.properties import BooleanProperty, ListProperty, NumericProperty, StringProperty
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.widget import Widget
from kivymd.app import MDApp
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDButton, MDButtonText, MDIconButton
from kivymd.uix.card import MDCard
from kivymd.uix.dialog import (
    MDDialog,
    MDDialogButtonContainer,
    MDDialogContentContainer,
    MDDialogHeadlineText,
)
from kivymd.uix.label import MDLabel
from kivymd.uix.scrollview import MDScrollView
from kivymd.uix.textfield import MDTextField


GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
SYSTEM_INSTRUCTION = (
    "Ты — Mira, персональный ИИ-помощник нового поколения на Android. "
    "Отвечай чётко, дружелюбно, современно и по делу на русском языке."
)


class GeminiHttpClient:
    """Лёгкий HTTPS-клиент к Gemini API на стандартной библиотеке Python."""

    def __init__(self, api_key: str = "", model: str = "gemini-4-neon"):
        self.api_key = api_key.strip()
        self.model = model
        self.history: list[dict] = []

    def reset_history(self) -> None:
        self.history = []

    def send_message(self, prompt: str) -> str:
        if not self.api_key:
            raise ValueError("Не указан GEMINI_API_KEY.")

        self.history.append({
            "role": "user",
            "parts": [{"text": prompt}],
        })

        payload = {
            "system_instruction": {
                "parts": [{"text": SYSTEM_INSTRUCTION}],
            },
            "contents": self.history,
        }

        url = f"{GEMINI_ENDPOINT.format(model=self.model)}?key={self.api_key}"
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                raw = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="ignore")
            self.history.pop()
            raise RuntimeError(f"HTTP {exc.code}: {err_body[:240]}") from exc
        except urllib.error.URLError as exc:
            self.history.pop()
            raise RuntimeError(f"Ошибка сети: {exc.reason}") from exc

        parsed = json.loads(raw)
        candidates = parsed.get("candidates") or []
        if not candidates:
            self.history.pop()
            return "Пустой ответ от модели."

        parts = (candidates[0].get("content") or {}).get("parts") or []
        reply_text = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
        if not reply_text:
            reply_text = "Модель вернула пустой текст."

        self.history.append({
            "role": "model",
            "parts": [{"text": reply_text}],
        })
        return reply_text


class MiraArcReactor(Widget):
    """Полый голографический HUD-реактор с адаптивной RGB-подсветкой."""

    hue = NumericProperty(0.55)
    angle_outer = NumericProperty(0.0)
    angle_inner = NumericProperty(360.0)
    pulse = NumericProperty(1.0)
    state = StringProperty("idle")  # idle | typing | thinking | live

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(
            pos=self._redraw,
            size=self._redraw,
            hue=self._redraw,
            angle_outer=self._redraw,
            angle_inner=self._redraw,
            pulse=self._redraw,
        )
        Clock.schedule_interval(self._tick, 1 / 60.0)

    def _tick(self, dt: float) -> None:
        speed_map = {
            "idle": (0.08, 28.0, 1.0),
            "typing": (0.28, 75.0, 1.04),
            "thinking": (0.45, 140.0, 1.08),
            "live": (0.35, 110.0, 1.12),
        }
        hue_speed, rot_speed, target_pulse = speed_map.get(self.state, (0.08, 28.0, 1.0))

        self.hue = (self.hue + dt * hue_speed) % 1.0
        self.angle_outer = (self.angle_outer + dt * rot_speed) % 360.0
        self.angle_inner = (self.angle_inner - dt * (rot_speed * 1.35)) % 360.0
        self.pulse += (target_pulse - self.pulse) * min(1.0, dt * 8.0)

    def _redraw(self, *_) -> None:
        self.canvas.clear()
        cx, cy = self.center
        base_r = min(self.width, self.height) * 0.42 * self.pulse
        if base_r <= 0:
            return

        r1, g1, b1 = colorsys.hsv_to_rgb(self.hue, 0.78, 0.96)
        r2, g2, b2 = colorsys.hsv_to_rgb((self.hue + 0.28) % 1.0, 0.82, 0.98)

        with self.canvas:
            Color(r1, g1, b1, 0.14)
            glow_r = base_r * 1.24
            Ellipse(pos=(cx - glow_r, cy - glow_r), size=(glow_r * 2, glow_r * 2))

            Color(r1, g1, b1, 0.92)
            Line(circle=(cx, cy, base_r, self.angle_outer, self.angle_outer + 115), width=dp(2.4))
            Line(circle=(cx, cy, base_r, self.angle_outer + 180, self.angle_outer + 295), width=dp(2.4))

            inner_r = base_r * 0.78
            Color(r2, g2, b2, 0.85)
            Line(circle=(cx, cy, inner_r, self.angle_inner, self.angle_inner + 140), width=dp(1.8))
            Line(circle=(cx, cy, inner_r, self.angle_inner + 200, self.angle_inner + 320), width=dp(1.8))

            core_r = base_r * 0.58
            Color(r1, g1, b1, 0.35)
            Line(circle=(cx, cy, core_r), width=dp(1.1))


class GlassMessageBubble(MDCard):
    """Стеклянная карточка сообщения в стиле Gemini 2026."""

    def __init__(self, text: str, is_user: bool, is_dark: bool, **kwargs):
        super().__init__(**kwargs)
        self.orientation = "vertical"
        self.size_hint_y = None
        self.adaptive_height = True
        self.padding = (dp(14), dp(10), dp(14), dp(10))
        self.radius = [
            dp(20),
            dp(20),
            dp(6) if is_user else dp(20),
            dp(20) if is_user else dp(6),
        ]
        self.elevation = 0

        if is_user:
            self.md_bg_color = (0.16, 0.38, 0.88, 1) if not is_dark else (0.20, 0.42, 0.92, 1)
            title_color = (0.82, 0.90, 1.0, 1)
            body_color = (1, 1, 1, 1)
        else:
            self.md_bg_color = (1, 1, 1, 0.90) if not is_dark else (0.13, 0.14, 0.16, 0.94)
            title_color = (0.15, 0.42, 0.85, 1) if not is_dark else (0.52, 0.76, 1.0, 1)
            body_color = (0.07, 0.09, 0.15, 1) if not is_dark else (0.93, 0.95, 0.98, 1)

        self.add_widget(
            MDLabel(
                text="Вы" if is_user else "Mira",
                theme_text_color="Custom",
                text_color=title_color,
                font_style="Label",
                role="small",
                bold=True,
                adaptive_height=True,
            )
        )
        self.add_widget(
            MDLabel(
                text=text,
                theme_text_color="Custom",
                text_color=body_color,
                font_style="Body",
                role="medium",
                adaptive_height=True,
            )
        )


class MiraAndroidApp(MDApp):
    """Android ИИ-ассистент Mira в стиле Gemini 2026."""

    is_dark = BooleanProperty(False)
    bg_color = ListProperty([0.95, 0.965, 0.99, 1])

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.model_id = "gemini-4-neon"
        self.model_label = "Mira • Pro"
        self.api_key = self._load_api_key()
        self.http_client = GeminiHttpClient(api_key=self.api_key, model=self.model_id)
        self._key_dialog: MDDialog | None = None
        self._key_input: MDTextField | None = None

    def _config_path(self) -> str:
        base_dir = self.user_data_dir if getattr(self, "user_data_dir", None) else "."
        return os.path.join(base_dir, "mira_config.json")

    def _load_api_key(self) -> str:
        env_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if env_key:
            return env_key
        cfg = self._config_path()
        if os.path.exists(cfg):
            try:
                with open(cfg, "r", encoding="utf-8") as f:
                    return json.load(f).get("api_key", "").strip()
            except Exception:
                return ""
        return ""

    def _save_api_key(self, key: str) -> None:
        self.api_key = key.strip()
        self.http_client.api_key = self.api_key
        try:
            os.makedirs(os.path.dirname(self._config_path()) or ".", exist_ok=True)
            with open(self._config_path(), "w", encoding="utf-8") as f:
                json.dump({"api_key": self.api_key}, f)
        except Exception:
            pass

    def build(self):
        self.theme_cls.theme_style = "Light"
        self.theme_cls.primary_palette = "Blue"

        self.root_stack = FloatLayout()

        self.main_layout = MDBoxLayout(
            orientation="vertical",
            padding=(dp(14), dp(12), dp(14), dp(12)),
            spacing=dp(10),
        )
        self._bind_bg(self.main_layout)

        top_bar = MDBoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        self.model_btn = MDButton(
            MDButtonText(text=self.model_label),
            style="tonal",
            on_release=self.toggle_model,
        )
        self.theme_btn = MDButton(
            MDButtonText(text="Gemini Light"),
            style="outlined",
            on_release=self.toggle_theme,
        )
        key_btn = MDIconButton(icon="key-variant", on_release=self.open_key_dialog)
        clear_btn = MDIconButton(icon="refresh", on_release=self.clear_chat)

        top_bar.add_widget(self.model_btn)
        top_bar.add_widget(Widget())
        top_bar.add_widget(self.theme_btn)
        top_bar.add_widget(key_btn)
        top_bar.add_widget(clear_btn)
        self.main_layout.add_widget(top_bar)

        hero_box = MDBoxLayout(
            orientation="vertical",
            size_hint_y=None,
            height=dp(156),
            spacing=dp(2),
        )
        reactor_holder = FloatLayout(size_hint_y=None, height=dp(116))
        self.reactor = MiraArcReactor(size_hint=(1, 1), pos_hint={"center_x": 0.5, "center_y": 0.5})
        self.hz_label = MDLabel(
            text="MIRA",
            halign="center",
            valign="middle",
            bold=True,
            theme_text_color="Custom",
            text_color=(0.10, 0.16, 0.28, 1),
            pos_hint={"center_x": 0.5, "center_y": 0.5},
        )
        reactor_holder.add_widget(self.reactor)
        reactor_holder.add_widget(self.hz_label)

        self.status_label = MDLabel(
            text="Привет! Я Mira. Готова к работе.",
            halign="center",
            font_style="Title",
            role="medium",
            theme_text_color="Custom",
            text_color=(0.12, 0.16, 0.24, 1),
            adaptive_height=True,
        )
        hero_box.add_widget(reactor_holder)
        hero_box.add_widget(self.status_label)
        self.main_layout.add_widget(hero_box)

        self.scroll = MDScrollView(do_scroll_x=False)
        self.messages_box = MDBoxLayout(
            orientation="vertical",
            size_hint_y=None,
            adaptive_height=True,
            spacing=dp(10),
            padding=(dp(2), dp(4), dp(2), dp(12)),
        )
        self.scroll.add_widget(self.messages_box)
        self.main_layout.add_widget(self.scroll)

        input_bar = MDBoxLayout(size_hint_y=None, height=dp(58), spacing=dp(8))
        self.input_field = MDTextField(
            hint_text="Спросите Mira...",
            mode="outlined",
            multiline=False,
            radius=[dp(24)] * 4,
        )
        self.input_field.bind(
            text=self._on_typing,
            on_text_validate=lambda *_: self.send_message(),
        )

        self.live_btn = MDIconButton(icon="waveform", style="tonal", on_release=self.open_live)
        self.send_btn = MDIconButton(
            icon="arrow-up",
            style="filled",
            on_release=lambda *_: self.send_message(),
        )

        input_bar.add_widget(self.input_field)
        input_bar.add_widget(self.live_btn)
        input_bar.add_widget(self.send_btn)
        self.main_layout.add_widget(input_bar)

        self.root_stack.add_widget(self.main_layout)

        self.live_overlay = self._build_live_overlay()
        self.live_overlay.opacity = 0
        self.live_overlay.disabled = True
        self.root_stack.add_widget(self.live_overlay)

        if not self.api_key:
            self._append_message(
                "Нажмите иконку ключа вверху, чтобы указать GEMINI_API_KEY и начать общение с Mira.",
                is_user=False,
            )

        return self.root_stack

    def _bind_bg(self, widget: Widget) -> None:
        with widget.canvas.before:
            self._bg_color_instr = Color(*self.bg_color)
            self._bg_rect = RoundedRectangle(pos=widget.pos, size=widget.size)

        def _update_rect(*_):
            self._bg_rect.pos = widget.pos
            self._bg_rect.size = widget.size

        widget.bind(pos=_update_rect, size=_update_rect)

    def _build_live_overlay(self) -> FloatLayout:
        overlay = FloatLayout()
        with overlay.canvas.before:
            Color(0.06, 0.08, 0.13, 0.96)
            rect = RoundedRectangle(pos=overlay.pos, size=overlay.size)
        overlay.bind(
            pos=lambda *_: setattr(rect, "pos", overlay.pos),
            size=lambda *_: setattr(rect, "size", overlay.size),
        )

        box = MDBoxLayout(
            orientation="vertical",
            padding=dp(24),
            spacing=dp(16),
            pos_hint={"center_x": 0.5, "center_y": 0.5},
        )
        box.add_widget(
            MDLabel(
                text="MIRA LIVE • ГОЛОСОВОЙ КАНАЛ",
                halign="center",
                bold=True,
                theme_text_color="Custom",
                text_color=(0.45, 0.85, 1, 1),
                adaptive_height=True,
            )
        )
        self.live_reactor = MiraArcReactor(size_hint=(1, 0.55))
        self.live_reactor.state = "live"
        box.add_widget(self.live_reactor)
        box.add_widget(
            MDLabel(
                text="Режим активного присутствия Mira",
                halign="center",
                theme_text_color="Custom",
                text_color=(1, 1, 1, 0.9),
                adaptive_height=True,
            )
        )
        close_btn = MDButton(
            MDButtonText(text="Завершить Live"),
            style="filled",
            pos_hint={"center_x": 0.5},
            on_release=self.close_live,
        )
        box.add_widget(close_btn)
        overlay.add_widget(box)
        return overlay

    def open_key_dialog(self, *_) -> None:
        if not self._key_dialog:
            self._key_input = MDTextField(
                text=self.api_key,
                hint_text="Вставьте GEMINI_API_KEY",
                mode="outlined",
            )
            content = MDDialogContentContainer(
                MDBoxLayout(
                    self._key_input,
                    orientation="vertical",
                    adaptive_height=True,
                    padding=(0, dp(8), 0, 0),
                ),
                orientation="vertical",
            )
            self._key_dialog = MDDialog(
                MDDialogHeadlineText(text="Ключ Gemini API"),
                content,
                MDDialogButtonContainer(
                    MDButton(MDButtonText(text="Отмена"), on_release=lambda *_: self._key_dialog.dismiss()),
                    MDButton(MDButtonText(text="Сохранить"), on_release=self._save_key_from_dialog),
                ),
            )
        else:
            self._key_input.text = self.api_key
        self._key_dialog.open()

    def _save_key_from_dialog(self, *_) -> None:
        if self._key_input is not None:
            self._save_api_key(self._key_input.text)
            self.status_label.text = "Ключ сохранён. Готова к работе!"
        if self._key_dialog:
            self._key_dialog.dismiss()

    def open_live(self, *_) -> None:
        self.reactor.state = "live"
        self.live_overlay.disabled = False
        Animation(opacity=1, duration=0.22).start(self.live_overlay)

    def close_live(self, *_) -> None:
        self.reactor.state = "idle"
        anim = Animation(opacity=0, duration=0.2)
        anim.bind(on_complete=lambda *_: setattr(self.live_overlay, "disabled", True))
        anim.start(self.live_overlay)

    def _on_typing(self, _, value: str) -> None:
        if self.reactor.state != "thinking":
            self.reactor.state = "typing" if value.strip() else "idle"

    def toggle_theme(self, *_) -> None:
        self.is_dark = not self.is_dark
        self.theme_cls.theme_style = "Dark" if self.is_dark else "Light"
        self.bg_color = [0.075, 0.078, 0.086, 1] if self.is_dark else [0.95, 0.965, 0.99, 1]
        self._bg_color_instr.rgba = self.bg_color
        self.theme_btn.children[0].text = "Gemini Dark" if self.is_dark else "Gemini Light"

        text_col = (0.93, 0.95, 0.99, 1) if self.is_dark else (0.10, 0.16, 0.28, 1)
        self.hz_label.text_color = text_col
        self.status_label.text_color = text_col

    def toggle_model(self, *_) -> None:
        if self.model_id == "gemini-4-neon":
            self.model_id = "gemini-4-hydrogen"
            self.model_label = "Mira • Flash"
        else:
            self.model_id = "gemini-4-neon"
            self.model_label = "Mira • Pro"
        self.http_client.model = self.model_id
        self.http_client.reset_history()
        self.model_btn.children[0].text = self.model_label
        self.status_label.text = f"Режим переключён: {self.model_label}"

    def clear_chat(self, *_) -> None:
        self.messages_box.clear_widgets()
        self.http_client.reset_history()
        self.reactor.state = "idle"
        self.status_label.text = "Новый диалог с Mira"

    def send_message(self) -> None:
        prompt = self.input_field.text.strip()
        if not prompt:
            return
        self.input_field.text = ""
        self._append_message(prompt, is_user=True)

        if not self.api_key:
            self._append_message("Укажите GEMINI_API_KEY через иконку ключа вверху.", is_user=False)
            return

        self.reactor.state = "thinking"
        self.status_label.text = "Mira анализирует запрос..."
        threading.Thread(target=self._ask_mira, args=(prompt,), daemon=True).start()

    def _ask_mira(self, prompt: str) -> None:
        try:
            reply = self.http_client.send_message(prompt)
        except Exception as exc:
            reply = f"Ошибка: {exc}"
        Clock.schedule_once(lambda *_: self._on_reply(reply), 0)

    def _on_reply(self, reply: str) -> None:
        self.reactor.state = "idle"
        self.status_label.text = "Привет! Я Mira. Готова к работе."
        self._append_message(reply, is_user=False)

    def _append_message(self, text: str, is_user: bool) -> None:
        bubble = GlassMessageBubble(text=text, is_user=is_user, is_dark=self.is_dark)
        self.messages_box.add_widget(bubble)
        Clock.schedule_once(lambda *_: setattr(self.scroll, "scroll_y", 0), 0.05)


if __name__ == "__main__":
    Window.size = (412, 900)
    MiraAndroidApp().run()
