import json
import queue
import re
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

# 尝试导入离线语音引擎，未安装时自动优雅降级
try:
    import pyttsx3
    HAS_TTS = True
except ImportError:
    HAS_TTS = False


def clean_text_for_tts(text: str) -> str:
    """清洗代码符号与 Emoji，使语音朗读更自然"""
    if not text:
        return ""
    text = re.sub(r"[\U00010000-\U0010ffff]", "", text)
    text = re.sub(r"__([a-zA-Z0-9_]+)__", r"双下划线 \1", text)
    for k, v in {"!=": "不等于", "==": "双等号", ">=": "大于等于", "<=": "小于等于", "()": ""}.items():
        text = text.replace(k, v)
    text = re.sub(r"[`#*>{}\[\]]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


class DesktopVoiceSpeaker:
    """后台守护线程语音播报器（不阻塞 Tkinter 主界面）"""
    def __init__(self, rate: int = 195):
        self.enabled = HAS_TTS
        self.rate = rate
        self._q = queue.Queue()
        if HAS_TTS:
            threading.Thread(target=self._worker, daemon=True).start()

    def _worker(self):
        try:
            engine = pyttsx3.init()
            engine.setProperty("rate", self.rate)
            for v in engine.getProperty("voices"):
                if any(k in v.name.lower() for k in ("chinese", "huihui", "yaoyao", "kangkang")):
                    engine.setProperty("voice", v.id)
                    break
            while True:
                text = self._q.get()
                if self.enabled and text:
                    engine.say(text)
                    engine.runAndWait()
        except Exception:
            self.enabled = False

    def speak(self, raw_text: str):
        if not HAS_TTS or not self.enabled or not raw_text:
            return
        while not self._q.empty():
            try:
                self._q.get_nowait()
            except queue.Empty:
                break
        self._q.put(clean_text_for_tts(raw_text))


class PythonAdventureApp:
    SAVE_FILE = Path("desktop_save.json")

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("🐍 Python 零基础冒险岛 · 500关桌面大师版")
        self.root.geometry("760x680")
        self.root.configure(bg="#161b22")
        self.root.minsize(680, 600)

        self.speaker = DesktopVoiceSpeaker()
        self.chapters = []
        self.levels = []
        self.current_idx = 0
        self.solved_set = set()
        self.wrong_set = set()
        self.review_mode = False
        self.level_solved = False

        self._load_progress()
        self._build_ui()
        self._auto_load_json()

    # ---------------- 存档管理 ----------------
    def _load_progress(self):
        if self.SAVE_FILE.exists():
            try:
                d = json.loads(self.SAVE_FILE.read_text(encoding="utf-8"))
                self.current_idx = d.get("current_idx", 0)
                self.solved_set = set(d.get("solved", []))
                self.wrong_set = set(d.get("wrong", []))
            except Exception:
                pass

    def _save_progress(self):
        data = {
            "current_idx": self.current_idx,
            "solved": sorted(self.solved_set),
            "wrong": sorted(self.wrong_set),
        }
        self.SAVE_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        self._update_status_labels()

    # ---------------- 界面构建 ----------------
    def _build_ui(self):
        # 顶部标题与状态栏
        header = tk.Frame(self.root, bg="#1f4260", pady=12, padx=16)
        header.pack(fill="x")

        tk.Label(
            header, text="🐍 Python 冒险岛 · 桌面版",
            bg="#1f4260", fg="#ffd43b", font=("Microsoft YaHei", 13, "bold")
        ).pack(side="left")

        status_frame = tk.Frame(header, bg="#1f4260")
        status_frame.pack(side="right")

        tts_text = "🗣️ 朗读:开" if self.speaker.enabled else "🤐 无语音库"
        self.tts_btn = tk.Button(
            status_frame, text=tts_text, command=self._toggle_tts,
            bg="#0d1117", fg="#ffffff", relief="flat", padx=10, pady=3, cursor="hand2"
        )
        self.tts_btn.pack(side="left", padx=4)

        self.progress_lbl = tk.Label(
            status_frame, text="0 / 0", bg="#0d1117", fg="#ffffff",
            font=("Microsoft YaHei", 9, "bold"), padx=10, pady=4
        )
        self.progress_lbl.pack(side="left", padx=4)

        self.solved_lbl = tk.Label(
            status_frame, text="已通关: 0", bg="#0d1117", fg="#7ee787",
            font=("Microsoft YaHei", 9, "bold"), padx=10, pady=4
        )
        self.solved_lbl.pack(side="left", padx=4)

        # 章节控制栏
        ctrl_bar = tk.Frame(self.root, bg="#21262d", pady=8, padx=16)
        ctrl_bar.pack(fill="x")

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TCombobox", fieldbackground="#161b22", background="#30363d", foreground="#e2e8f0")

        self.chapter_var = tk.StringVar()
        self.chapter_combo = ttk.Combobox(
            ctrl_bar, textvariable=self.chapter_var, state="readonly", width=36, font=("Microsoft YaHei", 10)
        )
        self.chapter_combo.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.chapter_combo.bind("<<ComboboxSelected>>", self._on_chapter_selected)

        self.review_btn = tk.Button(
            ctrl_bar, text="🎯 错题(0)", command=self._toggle_review,
            bg="#30363d", fg="#ffffff", relief="flat", padx=10, pady=4, cursor="hand2"
        )
        self.review_btn.pack(side="left", padx=3)

        tk.Button(
            ctrl_bar, text="📥 导入JSON", command=self._manual_import,
            bg="#30363d", fg="#ffffff", relief="flat", padx=10, pady=4, cursor="hand2"
        ).pack(side="left", padx=3)

        tk.Button(
            ctrl_bar, text="🔄 重置", command=self._reset_progress,
            bg="#30363d", fg="#ffffff", relief="flat", padx=8, pady=4, cursor="hand2"
        ).pack(side="left", padx=3)

        # 进度条
        self.progress_bar = ttk.Progressbar(self.root, orient="horizontal", mode="determinate")
        self.progress_bar.pack(fill="x")

        # 主内容卡片
        main = tk.Frame(self.root, bg="#21262d", padx=20, pady=16)
        main.pack(fill="both", expand=True, padx=14, pady=14)

        self.chapter_tag = tk.Label(
            main, text="第一章", bg="#2d2a1e", fg="#ffd43b",
            font=("Microsoft YaHei", 9, "bold"), padx=8, pady=2
        )
        self.chapter_tag.pack(anchor="w")

        self.title_lbl = tk.Label(
            main, text="加载中...", bg="#21262d", fg="#58a6ff",
            font=("Microsoft YaHei", 14, "bold"), pady=6
        )
        self.title_lbl.pack(anchor="w")

        # 剧情卡片 + 重听按钮
        story_frame = tk.Frame(main, bg="#161b22", highlightbackground="#ffd43b", highlightthickness=1, padx=12, pady=10)
        story_frame.pack(fill="x", pady=(4, 12))

        self.story_lbl = tk.Label(
            story_frame, text="", bg="#161b22", fg="#e2e8f0",
            font=("Microsoft YaHei", 10), justify="left", wraplength=580
        )
        self.story_lbl.pack(side="left", fill="x", expand=True)

        tk.Button(
            story_frame, text="🔁 重听", command=self._replay_story,
            bg="#1f3a52", fg="#58a6ff", relief="flat", padx=8, pady=3, cursor="hand2"
        ).pack(side="right", padx=(8, 0))

        # 代码展示与填空输入框
        code_panel = tk.Frame(main, bg="#0d1117", highlightbackground="#30363d", highlightthickness=1, padx=14, pady=12)
        code_panel.pack(fill="x", pady=(0, 10))

        self.code_text = tk.Text(
            code_panel, height=5, bg="#0d1117", fg="#c9d1d9",
            font=("Consolas", 11), relief="flat", wrap="none", state="disabled"
        )
        self.code_text.pack(fill="x")

        input_row = tk.Frame(code_panel, bg="#0d1117", pady=6)
        input_row.pack(fill="x")
        tk.Label(input_row, text="填入缺失代码：", bg="#0d1117", fg="#8b949e", font=("Microsoft YaHei", 10)).pack(side="left")

        self.answer_var = tk.StringVar()
        self.answer_entry = tk.Entry(
            input_row, textvariable=self.answer_var, bg="#161b22", fg="#ffd43b",
            insertbackground="#ffd43b", font=("Consolas", 12, "bold"), width=24,
            relief="solid", bd=1, justify="center"
        )
        self.answer_entry.pack(side="left", padx=8)
        self.answer_entry.bind("<Return>", lambda e: self._next_level() if self.level_solved else self._check_answer())

        # 候选快捷按钮区
        self.choices_frame = tk.Frame(main, bg="#21262d")
        self.choices_frame.pack(fill="x", pady=(0, 10))

        # 提示栏
        self.hint_lbl = tk.Label(
            main, text="", bg="#21262d", fg="#8b949e",
            font=("Microsoft YaHei", 9), justify="left", wraplength=680, cursor="hand2"
        )
        self.hint_lbl.pack(anchor="w", pady=(0, 12))
        self.hint_lbl.bind("<Button-1>", lambda e: self._speak_hint())

        # 操作按钮组
        btn_row = tk.Frame(main, bg="#21262d")
        btn_row.pack(fill="x")

        self.submit_btn = tk.Button(
            btn_row, text="▶ 运行代码 (Enter)", command=self._check_answer,
            bg="#2ea043", fg="#ffffff", font=("Microsoft YaHei", 11, "bold"),
            relief="flat", pady=8, cursor="hand2"
        )
        self.submit_btn.pack(side="left", fill="x", expand=True, padx=(0, 8))

        self.next_btn = tk.Button(
            btn_row, text="下一关 ➡ (Enter)", command=self._next_level,
            bg="#1f6feb", fg="#ffffff", font=("Microsoft YaHei", 11, "bold"),
            relief="flat", pady=8, cursor="hand2"
        )

        self.skip_btn = tk.Button(
            btn_row, text="跳过", command=self._skip_level,
            bg="#30363d", fg="#e2e8f0", font=("Microsoft YaHei", 10),
            relief="flat", padx=18, pady=8, cursor="hand2"
        )
        self.skip_btn.pack(side="right")

        # 终端输出与解析反馈区
        self.terminal_lbl = tk.Label(
            main, text="", bg="#0d1117", fg="#58a6ff",
            font=("Consolas", 10), justify="left", anchor="w", padx=12, pady=8
        )

        self.feedback_lbl = tk.Label(
            main, text="", bg="#21262d", fg="#7ee787",
            font=("Microsoft YaHei", 10), justify="left", anchor="w", wraplength=680, padx=12, pady=8
        )

    # ---------------- 数据加载与交互逻辑 ----------------
    def _auto_load_json(self):
        default_json = Path("levels.json")
        if default_json.exists():
            self._init_data(json.loads(default_json.read_text(encoding="utf-8")))
        else:
            messagebox.showinfo("提示", "未在当前目录找到 levels.json，请点击「📥 导入JSON」手动选择题库文件。")

    def _manual_import(self):
        path = filedialog.askopenfilename(title="选择题库 JSON 文件", filetypes=[("JSON 文件", "*.json")])
        if path:
            try:
                data = json.loads(Path(path).read_text(encoding="utf-8"))
                self._init_data(data)
            except Exception as e:
                messagebox.showerror("解析失败", f"JSON 文件格式有误：\n{e}")

    def _init_data(self, data: dict):
        self.chapters = data.get("chapters", ["默认章节"])
        raw_levels = data.get("levels", [])
        if not raw_levels:
            messagebox.showerror("错误", "题库中不包含 levels 数据！")
            return

        self.levels = []
        for idx, item in enumerate(raw_levels):
            self.levels.append({
                "id": idx,
                "chapterIdx": min(idx // 10, len(self.chapters) - 1),
                "title": f"第 {idx + 1} 关：{item.get('title', '')}",
                "story": item.get("story", ""),
                "codeBefore": item.get("codeBefore", ""),
                "codeAfter": item.get("codeAfter", ""),
                "answer": item.get("answer", []),
                "choices": item.get("choices", []),
                "output": item.get("output", ">>> 执行成功"),
                "hint": f"💡 提示：{item.get('hint', '')}",
                "explanation": f"🎉 {item.get('explanation', '')}",
            })

        self.chapter_combo["values"] = self.chapters
        self.current_idx = min(self.current_idx, len(self.levels) - 1)
        self._load_level()

    def _update_status_labels(self):
        total = len(self.levels)
        self.progress_lbl.config(text=f"{self.current_idx + 1} / {total}")
        self.solved_lbl.config(text=f"已通关: {len(self.solved_set)}")
        self.review_btn.config(
            text=f"🎯 错题({len(self.wrong_set)})",
            bg="#da3633" if self.review_mode else "#30363d"
        )
        if total > 0:
            self.progress_bar["value"] = (len(self.solved_set) / total) * 100

    def _load_level(self):
        if not self.levels:
            return
        self.level_solved = False
        lvl = self.levels[self.current_idx]
        self._save_progress()

        self.chapter_combo.current(lvl["chapterIdx"])
        self.chapter_tag.config(text=self.chapters[lvl["chapterIdx"]])
        self.title_lbl.config(text=lvl["title"])
        self.story_lbl.config(text=lvl["story"])
        self.hint_lbl.config(text=lvl["hint"])

        # 更新代码预览框（用 [  ?  ] 标出填空位置）
        preview = f"{lvl['codeBefore']}[  ?  ]{lvl['codeAfter']}"
        self.code_text.config(state="normal")
        self.code_text.delete("1.0", "end")
        self.code_text.insert("1.0", preview)
        self.code_text.config(state="disabled")

        self.answer_var.set("")
        self.answer_entry.config(state="normal")
        self.answer_entry.focus_set()

        # 渲染候选词芯片按钮
        for widget in self.choices_frame.winfo_children():
            widget.destroy()
        for ch in lvl["choices"]:
            tk.Button(
                self.choices_frame, text=ch,
                command=lambda val=ch: self._fill_choice(val),
                bg="#161b22", fg="#ffd43b", font=("Consolas", 10, "bold"),
                relief="solid", bd=1, padx=12, pady=4, cursor="hand2"
            ).pack(side="left", padx=(0, 8))

        self.terminal_lbl.pack_forget()
        self.feedback_lbl.pack_forget()
        self.next_btn.pack_forget()
        self.submit_btn.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.skip_btn.pack(side="right")

        self._replay_story()

    def _fill_choice(self, val: str):
        if not self.level_solved:
            self.answer_var.set(val)
            self.answer_entry.focus_set()

    def _check_answer(self):
        if not self.levels or self.level_solved:
            return
        lvl = self.levels[self.current_idx]
        user_val = self.answer_var.get().strip()

        if user_val in lvl["answer"]:
            self.level_solved = True
            self.solved_set.add(self.current_idx)
            self.wrong_set.discard(self.current_idx)
            self._save_progress()

            self.answer_entry.config(state="disabled")
            self.terminal_lbl.config(text=lvl["output"])
            self.terminal_lbl.pack(fill="x", pady=(10, 4))

            self.feedback_lbl.config(text=lvl["explanation"], bg="#162b21", fg="#7ee787")
            self.feedback_lbl.pack(fill="x", pady=(4, 0))

            self.submit_btn.pack_forget()
            self.skip_btn.pack_forget()
            self.next_btn.pack(side="left", fill="x", expand=True)

            self.speaker.speak(f"回答正确！{lvl['explanation']}")
        else:
            self.wrong_set.add(self.current_idx)
            self._save_progress()

            self.terminal_lbl.config(text=f"SyntaxError / NameError: 无效的输入 '{user_val or '空'}'")
            self.terminal_lbl.pack(fill="x", pady=(10, 4))

            self.feedback_lbl.config(
                text="❌ 运行报错啦（已自动收入错题本）！请检查拼写或点击上方候选词填入。",
                bg="#2d191c", fg="#ff7b72"
            )
            self.feedback_lbl.pack(fill="x", pady=(4, 0))
            self.speaker.speak("代码运行报错啦，请检查语法或点击候选词填入。")

    def _skip_level(self):
        if not self.levels or self.level_solved:
            return
        self.level_solved = True
        self.wrong_set.add(self.current_idx)
        self._save_progress()

        lvl = self.levels[self.current_idx]
        ans = lvl["answer"][0]
        self.answer_var.set(ans)
        self.answer_entry.config(state="disabled")

        self.terminal_lbl.config(text=lvl["output"])
        self.terminal_lbl.pack(fill="x", pady=(10, 4))

        msg = f"⏭️ 已跳过（已收入错题本）。正确答案是「{ans}」。{lvl['explanation']}"
        self.feedback_lbl.config(text=msg, bg="#2d191c", fg="#ff7b72")
        self.feedback_lbl.pack(fill="x", pady=(4, 0))

        self.submit_btn.pack_forget()
        self.skip_btn.pack_forget()
        self.next_btn.pack(side="left", fill="x", expand=True)

        self.speaker.speak(f"已跳过。正确答案是 {ans}。{lvl['explanation']}")

    def _next_level(self):
        if self.review_mode:
            remaining = sorted(self.wrong_set)
            if not remaining:
                self.review_mode = False
                self._update_status_labels()
                messagebox.showinfo("恭喜", "🎉 错题本里的所有关卡已全部攻克！")
                return
            nxt = next((i for i in remaining if i > self.current_idx), remaining[0])
            self.current_idx = nxt
            self._load_level()
            return

        if self.current_idx < len(self.levels) - 1:
            self.current_idx += 1
            self._load_level()
        else:
            messagebox.showinfo("通关", f"🏆 恭喜抵达终点！累计独立通关 {len(self.solved_set)} / {len(self.levels)} 关！")

    def _on_chapter_selected(self, event=None):
        ch_idx = self.chapter_combo.current()
        if ch_idx >= 0 and self.levels:
            self.review_mode = False
            self.current_idx = min(ch_idx * 10, len(self.levels) - 1)
            self._load_level()

    def _toggle_review(self):
        if not self.levels:
            return
        if not self.review_mode:
            if not self.wrong_set:
                messagebox.showinfo("错题本", "🎉 当前错题本为空，没有需要重练的关卡！")
                return
            self.review_mode = True
            self.current_idx = sorted(self.wrong_set)[0]
        else:
            self.review_mode = False
        self._load_level()

    def _toggle_tts(self):
        if not HAS_TTS:
            messagebox.showinfo("语音提示", "当前未安装 pyttsx3 库。\n运行 pip install pyttsx3 后重启即可启用离线语音朗读！")
            return
        self.speaker.enabled = not self.speaker.enabled
        self.tts_btn.config(text="🗣️ 朗读:开" if self.speaker.enabled else "🤐 朗读:关")
        if self.speaker.enabled:
            self._replay_story()

    def _replay_story(self):
        if self.levels:
            lvl = self.levels[self.current_idx]
            self.speaker.speak(f"{lvl['title']}。{lvl['story']}")

    def _speak_hint(self):
        if self.levels:
            self.speaker.speak(self.levels[self.current_idx]["hint"])

    def _reset_progress(self):
        if messagebox.askyesno("确认重置", "确定要清空所有通关进度与错题记录并从第 1 关重新开始吗？"):
            self.solved_set.clear()
            self.wrong_set.clear()
            self.review_mode = False
            self.current_idx = 0
            self._save_progress()
            self._load_level()


if __name__ == "__main__":
    app_root = tk.Tk()
    PythonAdventureApp(app_root)
    app_root.mainloop()
