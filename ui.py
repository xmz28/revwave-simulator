from __future__ import annotations

import math
import time
import tkinter as tk
from tkinter import messagebox, ttk

from audio_output import AudioOutput
from config import EngineConfig
from engine_sound_engine import EngineSoundEngine
from input_xbox import DriverControls, XboxInput
from transmission import TransmissionController
from vehicle_presets import PRESETS


BG = "#0b0f14"
PANEL = "#121923"
PANEL_2 = "#18212d"
TEXT = "#edf3f8"
MUTED = "#8392a5"
ACCENT = "#ff8a36"
GREEN = "#3ddc97"
TRACK = "#263342"
BRAKE = "#ff5f62"


class EngineDashboard:
    def __init__(self, config: EngineConfig, engine: EngineSoundEngine, xbox: XboxInput,
                 audio: AudioOutput, transmission: TransmissionController):
        self.config, self.engine, self.xbox, self.audio = config, engine, xbox, audio
        self.transmission = transmission
        self.defaults = EngineConfig()
        self.root = tk.Tk()
        self.root.title("Engine Sound Lab")
        self.root.geometry("1000x830")
        self.root.minsize(920, 810)
        self.root.configure(bg=BG)
        self.root.protocol("WM_DELETE_WINDOW", self._close)
        self.last_time = time.perf_counter()
        self.audio_error = None
        self._throttle_dragging = False
        self._brake_dragging = False
        self._pending_shift_up = False
        self._pending_shift_down = False

        self.manual_mode = tk.BooleanVar(value=False)
        self.manual_throttle = tk.DoubleVar(value=0.0)
        self.manual_brake = tk.DoubleVar(value=0.0)
        self.automatic_mode = tk.BooleanVar(value=True)
        self.status_text = tk.StringVar(value="正在启动音频")
        self.preset_var = tk.StringVar(value=self.engine.current_preset.display_name)
        self.preset_description = tk.StringVar(value=self.engine.preset_description)
        self.follow_system_audio = tk.BooleanVar(value=True)
        self.device_var = tk.StringVar(value="正在读取系统默认设备")
        self.drive_debug_text = tk.StringVar(value="rearWheelRpm 0.0  ·  throttle 0%  ·  clutch 1.00")
        self.metric_vars = {name: tk.StringVar(value="--") for name in
                            ("rpm", "speed", "gear", "current", "load", "brake")}
        self.param_vars: dict[str, tk.DoubleVar] = {}
        self.layer_bars: list[ttk.Progressbar] = []
        self.layer_values: list[tk.StringVar] = []
        self.device_label_to_index: dict[str, int] = {}
        self.preset_display_to_key = {preset.display_name: key for key, preset in PRESETS.items()}
        self._configure_style()
        self._build()
        self._automatic_changed()
        self.root.bind("<KeyPress-a>", lambda event: self._queue_shift(1))
        self.root.bind("<KeyPress-A>", lambda event: self._queue_shift(1))
        self.root.bind("<KeyPress-b>", lambda event: self._queue_shift(-1))
        self.root.bind("<KeyPress-B>", lambda event: self._queue_shift(-1))
        self.root.bind("<KeyPress-x>", lambda event: self._toggle_transmission_mode())
        self.root.bind("<KeyPress-X>", lambda event: self._toggle_transmission_mode())
        self.root.bind_all("<ButtonRelease-1>", self._release_pedals, add="+")

    def _configure_style(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("Engine.Horizontal.TProgressbar", troughcolor=TRACK, background=ACCENT, borderwidth=0)
        style.configure("TCheckbutton", background=PANEL, foreground=TEXT, font=("Microsoft YaHei UI", 10))
        style.map("TCheckbutton", background=[("active", PANEL)], foreground=[("active", TEXT)])

    def _label(self, parent, text="", size=10, color=TEXT, weight="normal", **kwargs):
        return tk.Label(parent, text=text, bg=kwargs.pop("bg", parent.cget("bg")), fg=color,
                        font=("Microsoft YaHei UI", size, weight), **kwargs)

    def _build(self) -> None:
        header = tk.Frame(self.root, bg=BG, padx=28, pady=20)
        header.pack(fill="x")
        title_box = tk.Frame(header, bg=BG)
        title_box.pack(side="left")
        self._label(title_box, "ENGINE SOUND LAB", 18, TEXT, "bold").pack(anchor="w")
        self._label(title_box, "实时发动机声浪调音台", 10, MUTED).pack(anchor="w", pady=(3, 0))

        self.audio_button = tk.Button(header, text="停止声音", command=self._toggle_audio, bg=ACCENT, fg="#15100c",
                                      activebackground="#ffa15f", relief="flat", padx=18, pady=9,
                                      font=("Microsoft YaHei UI", 10, "bold"), cursor="hand2")
        self.audio_button.pack(side="right")
        status = tk.Frame(header, bg=BG)
        status.pack(side="right", padx=20)
        self._label(status, textvariable=self.status_text, size=10, color=GREEN).pack(anchor="e")
        self._label(status, self.xbox.name, 9, MUTED).pack(anchor="e", pady=(3, 0))

        body = tk.Frame(self.root, bg=BG, padx=28, pady=0)
        body.pack(fill="both", expand=True)

        selectors = tk.Frame(body, bg=PANEL, padx=16, pady=11, highlightthickness=1, highlightbackground="#202b38")
        selectors.pack(fill="x", pady=(0, 12))
        self._label(selectors, "车辆预设", 8, MUTED, "bold").pack(side="left", padx=(0, 8))
        self.preset_combo = ttk.Combobox(selectors, state="readonly", width=22, textvariable=self.preset_var,
                                         values=[p.display_name for p in PRESETS.values()], font=("Microsoft YaHei UI", 9))
        self.preset_combo.pack(side="left")
        self.preset_combo.bind("<<ComboboxSelected>>", self._preset_changed)
        self._label(selectors, textvariable=self.preset_description, size=8, color=MUTED).pack(side="left", padx=10)

        tk.Button(selectors, text="刷新设备", command=self._refresh_audio_devices, bg=PANEL_2, fg=TEXT,
                  activebackground=TRACK, activeforeground=TEXT, relief="flat", padx=9, pady=4,
                  font=("Microsoft YaHei UI", 8), cursor="hand2").pack(side="right")
        self.device_combo = ttk.Combobox(selectors, state="disabled", width=34, textvariable=self.device_var,
                                         font=("Microsoft YaHei UI", 9))
        self.device_combo.pack(side="right", padx=8)
        self.device_combo.bind("<<ComboboxSelected>>", self._device_changed)
        ttk.Checkbutton(selectors, text="跟随系统音响", variable=self.follow_system_audio,
                        command=self._follow_audio_changed).pack(side="right")
        self._refresh_audio_device_list()

        metrics = tk.Frame(body, bg=BG)
        metrics.pack(fill="x")
        cards = (("rpm", "ENGINE RPM", "rpm"), ("speed", "SPEED", "km/h"),
                 ("gear", "GEAR", "挡"), ("current", "BUS CURRENT", "A"),
                 ("load", "ENGINE LOAD", "%"), ("brake", "BRAKE", "%"))
        for i, (key, label, unit) in enumerate(cards):
            card = tk.Frame(metrics, bg=PANEL, padx=12, pady=12, highlightthickness=1, highlightbackground="#202b38")
            card.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 4, 0 if i == len(cards) - 1 else 4))
            metrics.columnconfigure(i, weight=1)
            self._label(card, label, 8, MUTED, "bold").pack(anchor="w")
            line = tk.Frame(card, bg=PANEL)
            line.pack(anchor="w", pady=(7, 0))
            self._label(line, textvariable=self.metric_vars[key], size=18, color=TEXT, weight="bold").pack(side="left")
            self._label(line, unit, 9, MUTED).pack(side="left", padx=(6, 0), pady=(8, 0))

        lower = tk.Frame(body, bg=BG)
        lower.pack(fill="both", expand=True, pady=(14, 20))
        lower.columnconfigure(0, weight=5)
        lower.columnconfigure(1, weight=4)
        lower.rowconfigure(0, weight=1)

        left = tk.Frame(lower, bg=PANEL, padx=20, pady=18, highlightthickness=1, highlightbackground="#202b38")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        right = tk.Frame(lower, bg=PANEL, padx=20, pady=18, highlightthickness=1, highlightbackground="#202b38")
        right.grid(row=0, column=1, sticky="nsew", padx=(7, 0))

        self._label(left, "输入控制", 12, TEXT, "bold").pack(anchor="w")
        self._label(left, "Xbox RT 油门 / LT 刹车；电脑滑杆松手自动回零。", 9, MUTED).pack(anchor="w", pady=(3, 8))
        mode_row = tk.Frame(left, bg=PANEL)
        mode_row.pack(fill="x")
        ttk.Checkbutton(mode_row, text="使用电脑控制", variable=self.manual_mode,
                        command=self._control_mode_changed).pack(side="left")
        ttk.Checkbutton(mode_row, text="自动挡", variable=self.automatic_mode,
                        command=self._automatic_changed).pack(side="left", padx=(18, 0))

        pedals = tk.Frame(left, bg=PANEL)
        pedals.pack(fill="x", pady=(8, 0))
        pedals.columnconfigure(0, weight=1)
        pedals.columnconfigure(1, weight=1)
        throttle_box = tk.Frame(pedals, bg=PANEL)
        throttle_box.grid(row=0, column=0, sticky="ew", padx=(0, 7))
        brake_box = tk.Frame(pedals, bg=PANEL)
        brake_box.grid(row=0, column=1, sticky="ew", padx=(7, 0))

        throttle_line = tk.Frame(throttle_box, bg=PANEL)
        throttle_line.pack(fill="x")
        self._label(throttle_line, "油门 RT", 8, MUTED, "bold").pack(side="left")
        self.throttle_text = tk.StringVar(value="0 %")
        self._label(throttle_line, textvariable=self.throttle_text, size=10, color=ACCENT, weight="bold").pack(side="right")
        self.throttle_scale = tk.Scale(throttle_box, from_=0, to=100, orient="horizontal",
                                       variable=self.manual_throttle, command=self._manual_throttle_changed,
                                       showvalue=False, bg=PANEL, fg=TEXT, troughcolor=TRACK, activebackground=ACCENT,
                                       highlightthickness=0, sliderrelief="flat", resolution=1)
        self.throttle_scale.pack(fill="x")
        self.throttle_scale.bind("<ButtonPress-1>", lambda event: setattr(self, "_throttle_dragging", True))

        brake_line = tk.Frame(brake_box, bg=PANEL)
        brake_line.pack(fill="x")
        self._label(brake_line, "刹车 LT", 8, MUTED, "bold").pack(side="left")
        self.brake_text = tk.StringVar(value="0 %")
        self._label(brake_line, textvariable=self.brake_text, size=10, color=BRAKE, weight="bold").pack(side="right")
        self.brake_scale = tk.Scale(brake_box, from_=0, to=100, orient="horizontal", variable=self.manual_brake,
                                    command=self._manual_brake_changed, showvalue=False, bg=PANEL, fg=TEXT,
                                    troughcolor=TRACK, activebackground=BRAKE, highlightthickness=0,
                                    sliderrelief="flat", resolution=1)
        self.brake_scale.pack(fill="x")
        self.brake_scale.bind("<ButtonPress-1>", lambda event: setattr(self, "_brake_dragging", True))

        shift_row = tk.Frame(left, bg=PANEL)
        shift_row.pack(fill="x", pady=(7, 0))
        self.shift_down_button = tk.Button(shift_row, text="降挡  B", command=lambda: self._queue_shift(-1),
                                           bg=PANEL_2, fg=TEXT, activebackground=TRACK, activeforeground=TEXT,
                                           relief="flat", padx=11, pady=5, font=("Microsoft YaHei UI", 8))
        self.shift_down_button.pack(side="left")
        self.shift_up_button = tk.Button(shift_row, text="升挡  A", command=lambda: self._queue_shift(1),
                                         bg=PANEL_2, fg=TEXT, activebackground=TRACK, activeforeground=TEXT,
                                         relief="flat", padx=11, pady=5, font=("Microsoft YaHei UI", 8))
        self.shift_up_button.pack(side="left", padx=7)
        self.gear_hint = tk.StringVar(value="自动换挡已开启")
        self._label(shift_row, textvariable=self.gear_hint, size=8, color=MUTED).pack(side="right")
        self._label(left, textvariable=self.drive_debug_text, size=8, color=MUTED).pack(anchor="w", pady=(7, 0))

        tk.Frame(left, bg="#202b38", height=1).pack(fill="x", pady=15)
        self._label(left, "混音层", 12, TEXT, "bold").pack(anchor="w", pady=(0, 10))
        for name in self.config.layer_names:
            row = tk.Frame(left, bg=PANEL)
            row.pack(fill="x", pady=4)
            self._label(row, name.upper(), 8, MUTED, "bold", width=6, anchor="w").pack(side="left")
            value = tk.StringVar(value="0.00")
            self.layer_values.append(value)
            self._label(row, textvariable=value, size=9, color=TEXT, width=5, anchor="e").pack(side="right")
            bar = ttk.Progressbar(row, style="Engine.Horizontal.TProgressbar", maximum=1.0)
            bar.pack(side="left", fill="x", expand=True, padx=8)
            self.layer_bars.append(bar)

        tune_header = tk.Frame(right, bg=PANEL)
        tune_header.pack(fill="x")
        self._label(tune_header, "实时调音", 12, TEXT, "bold").pack(side="left")
        tk.Button(tune_header, text="恢复默认", command=self._reset_defaults, bg=PANEL_2, fg=TEXT,
                  activebackground=TRACK, activeforeground=TEXT, relief="flat", padx=10, pady=5,
                  font=("Microsoft YaHei UI", 9), cursor="hand2").pack(side="right")

        controls = (
            ("master_volume", "总音量", 0.0, 0.75, 0.01),
            ("distortion_amount", "失真强度", 0.0, 4.0, 0.05),
            ("low_frequency_thickness", "低频厚度", 0.0, 0.65, 0.01),
            ("mechanical_noise", "机械质感", 0.0, 0.45, 0.01),
            ("rise_smoothing", "升转速度", 0.5, 14.0, 0.1),
            ("fall_smoothing", "降转速度", 0.3, 6.0, 0.1),
            ("gear_ratio", "转速比", 3.0, 14.0, 0.1),
            ("brake_strength", "刹车力度", 0.35, 2.5, 0.05),
        )
        controls_grid = tk.Frame(right, bg=PANEL)
        controls_grid.pack(fill="both", expand=True, pady=(6, 0))
        controls_grid.columnconfigure(0, weight=1)
        controls_grid.columnconfigure(1, weight=1)
        for i, (attr, label, lo, hi, resolution) in enumerate(controls):
            self._add_parameter(controls_grid, attr, label, lo, hi, resolution, i // 4, i % 4)

    def _add_parameter(self, parent, attr, label, lo, hi, resolution, column, row_index) -> None:
        row = tk.Frame(parent, bg=PANEL)
        row.grid(row=row_index * 2, column=column, sticky="ew", padx=(0, 8) if column == 0 else (8, 0), pady=(8, 0))
        self._label(row, label, 9, MUTED).pack(side="left")
        value_text = tk.StringVar()
        self._label(row, textvariable=value_text, size=9, color=TEXT, weight="bold").pack(side="right")
        variable = tk.DoubleVar(value=getattr(self.config, attr))
        self.param_vars[attr] = variable

        def changed(value, key=attr, shown=value_text):
            number = float(value)
            setattr(self.config, key, number)
            shown.set(f"{number:.2f}")

        scale = tk.Scale(parent, from_=lo, to=hi, orient="horizontal", variable=variable, command=changed,
                         showvalue=False, resolution=resolution, bg=PANEL, troughcolor=TRACK,
                         activebackground=ACCENT, highlightthickness=0, sliderrelief="flat",
                         width=10, sliderlength=16)
        scale.grid(row=row_index * 2 + 1, column=column, sticky="ew", padx=(0, 8) if column == 0 else (8, 0))
        changed(str(variable.get()))

    def _manual_throttle_changed(self, value) -> None:
        self.throttle_text.set(f"{float(value):.0f} %")

    def _manual_brake_changed(self, value) -> None:
        self.brake_text.set(f"{float(value):.0f} %")

    def _release_pedals(self, event=None) -> None:
        self._throttle_dragging = False
        self._brake_dragging = False

    def _control_mode_changed(self) -> None:
        self._throttle_dragging = self._brake_dragging = False
        self.manual_throttle.set(0.0)
        self.manual_brake.set(0.0)

    def _automatic_changed(self) -> None:
        self.transmission.set_automatic(self.automatic_mode.get())
        self.gear_hint.set("自动挡（X 切换）" if self.automatic_mode.get() else "手动挡：A 升挡 / B 降挡")
        state = "disabled" if self.automatic_mode.get() else "normal"
        self.shift_up_button.configure(state=state)
        self.shift_down_button.configure(state=state)

    def _queue_shift(self, direction: int) -> None:
        if self.automatic_mode.get():
            return
        if direction > 0:
            self._pending_shift_up = True
        else:
            self._pending_shift_down = True

    def _toggle_transmission_mode(self) -> None:
        self.automatic_mode.set(not self.automatic_mode.get())
        self._automatic_changed()

    def _sync_tuning_controls(self) -> None:
        for attr, variable in self.param_vars.items():
            variable.set(getattr(self.config, attr))

    def _preset_changed(self, event=None) -> None:
        key = self.preset_display_to_key.get(self.preset_var.get())
        if not key:
            return
        self.engine.apply_preset(key)
        self.transmission.reset()
        self.manual_throttle.set(0.0)
        self.manual_brake.set(0.0)
        self.preset_description.set(self.engine.preset_description)
        self._sync_tuning_controls()

    def _reset_defaults(self) -> None:
        key = self.engine.current_preset.key
        master = self.defaults.master_volume
        self.config.rise_smoothing = self.defaults.rise_smoothing
        self.config.fall_smoothing = self.defaults.fall_smoothing
        self.config.master_volume = master
        self.engine.apply_preset(key)
        self._sync_tuning_controls()

    def _refresh_audio_device_list(self) -> None:
        try:
            devices = self.audio.list_output_devices()
            self.device_label_to_index = {d.label: d.index for d in devices}
            self.device_combo["values"] = list(self.device_label_to_index)
            if self.follow_system_audio.get():
                endpoint = self.audio.get_system_default_name() or "系统默认设备"
                self.device_var.set(endpoint)
            elif devices and self.device_var.get() not in self.device_label_to_index:
                self.device_var.set(devices[0].label)
        except Exception as exc:
            self.status_text.set(f"读取音频设备失败：{exc}")

    def _refresh_audio_devices(self) -> None:
        try:
            self.audio.refresh_and_reopen()
            self._refresh_audio_device_list()
            self.device_var.set(self.audio.current_device_name or self.audio.get_system_default_name())
            self.status_text.set("音频设备已刷新")
        except Exception as exc:
            messagebox.showerror("刷新音频设备失败", str(exc))

    def _follow_audio_changed(self) -> None:
        follow = self.follow_system_audio.get()
        self.device_combo.configure(state="disabled" if follow else "readonly")
        try:
            if follow:
                self.audio.select_device(None, True)
                self.device_var.set(self.audio.current_device_name or self.audio.get_system_default_name())
            else:
                self._refresh_audio_device_list()
                index = self.device_label_to_index.get(self.device_var.get())
                if index is None and self.device_label_to_index:
                    label, index = next(iter(self.device_label_to_index.items()))
                    self.device_var.set(label)
                self.audio.select_device(index, False)
            self.status_text.set("实时播放中" if self.audio.running else "音频已暂停")
        except Exception as exc:
            messagebox.showerror("切换音频设备失败", str(exc))

    def _device_changed(self, event=None) -> None:
        if self.follow_system_audio.get():
            return
        index = self.device_label_to_index.get(self.device_var.get())
        if index is None:
            return
        try:
            self.audio.select_device(index, False)
            self.status_text.set(f"输出：{self.audio.current_device_name}")
        except Exception as exc:
            messagebox.showerror("切换音频设备失败", str(exc))

    def _toggle_audio(self) -> None:
        try:
            if self.audio.running:
                self.audio.stop()
                self.audio_button.configure(text="启动声音", bg=PANEL_2, fg=TEXT)
                self.status_text.set("音频已暂停")
            else:
                self.audio.start()
                self.audio_button.configure(text="停止声音", bg=ACCENT, fg="#15100c")
                self.status_text.set("实时播放中")
        except Exception as exc:
            messagebox.showerror("音频设备错误", str(exc))

    def _tick(self) -> None:
        now = time.perf_counter()
        dt, self.last_time = min(now - self.last_time, 0.1), now
        if not self._throttle_dragging and self.manual_throttle.get() > 0.0:
            value = self.manual_throttle.get() * math.exp(-self.config.throttle_return_speed * dt)
            self.manual_throttle.set(0.0 if value < 0.25 else value)
        if not self._brake_dragging and self.manual_brake.get() > 0.0:
            value = self.manual_brake.get() * math.exp(-self.config.brake_return_speed * dt)
            self.manual_brake.set(0.0 if value < 0.25 else value)

        if self.manual_mode.get():
            controls = DriverControls(self.manual_throttle.get() / 100.0, self.manual_brake.get() / 100.0,
                                      self._pending_shift_up, self._pending_shift_down)
        else:
            xbox_controls = self.xbox.update(dt)
            if xbox_controls.toggle_transmission:
                self._toggle_transmission_mode()
            controls = DriverControls(xbox_controls.throttle, xbox_controls.brake,
                                      xbox_controls.shift_up or self._pending_shift_up,
                                      xbox_controls.shift_down or self._pending_shift_down, False)
            # In Xbox mode the same sliders become live pedal indicators.
            self.manual_throttle.set(controls.throttle * 100.0)
            self.manual_brake.set(controls.brake * 100.0)
        self._pending_shift_up = self._pending_shift_down = False
        drive = self.transmission.update(controls, dt)
        self.engine.set_inputs(drive.wheel_rpm, drive.bus_current, drive.target_engine_rpm, drive.clutch)

        t = self.engine.telemetry
        self.metric_vars["rpm"].set(f"{t.virtual_engine_rpm:,.0f}")
        self.metric_vars["speed"].set(f"{drive.speed_kmh:,.0f}")
        self.metric_vars["gear"].set(str(drive.gear))
        self.metric_vars["current"].set(f"{t.bus_current:,.1f}")
        self.metric_vars["load"].set(f"{t.engine_load * 100:,.0f}")
        self.metric_vars["brake"].set(f"{drive.brake * 100:,.0f}")
        self.drive_debug_text.set(
            f"rearWheelRpm {drive.wheel_rpm:,.1f}  ·  throttle {drive.throttle * 100:.0f}%  ·  clutch {drive.clutch:.2f}"
        )
        if drive.shifting:
            self.gear_hint.set(f"正在换入 {drive.gear} 挡")
        elif drive.automatic:
            self.gear_hint.set("自动挡（X 切换）")
        else:
            self.gear_hint.set("手动挡：A 升挡 / B 降挡")
        for bar, label, weight in zip(self.layer_bars, self.layer_values, t.weights):
            bar["value"] = weight
            label.set(f"{weight:.2f}")
        self.root.after(33, self._tick)

    def _poll_audio_device(self) -> None:
        try:
            if self.audio.poll_system_default():
                self.device_var.set(self.audio.current_device_name)
                self.status_text.set(f"已跟随系统切换：{self.audio.current_device_name}")
        except Exception as exc:
            self.status_text.set(f"自动切换音频失败：{exc}")
        self.root.after(1000, self._poll_audio_device)

    def _close(self) -> None:
        try:
            self.audio.close()
        finally:
            self.xbox.close()
            self.root.destroy()

    def run(self) -> None:
        try:
            self.audio.start()
            self.status_text.set("实时播放中")
            self.device_var.set(self.audio.current_device_name)
        except Exception as exc:
            self.status_text.set("音频启动失败")
            self.audio_button.configure(text="启动声音", bg=PANEL_2, fg=TEXT)
            error_message = str(exc)
            self.root.after(100, lambda: messagebox.showerror("音频设备错误", error_message))
        self.root.after(33, self._tick)
        self.root.after(1000, self._poll_audio_device)
        self.root.mainloop()
