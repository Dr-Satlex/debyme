import customtkinter as ctk
import requests
import json
import time
import re
import queue
import base64
import hashlib
import os
import sys
import tempfile
import threading
from datetime import datetime
from pathlib import Path

# ─────────────────────────────────────────────────────────────────────────────
# SECURE CONFIG (Cross-Platform Safe Paths)
# ─────────────────────────────────────────────────────────────────────────────
SALT = b"de8e_4rg0n_5alt_2025"

def _get_app_data_dir() -> Path:
    if os.name == 'nt':  # Windows
        base = Path(os.environ.get('APPDATA', Path.home() / 'AppData/Roaming'))
    elif sys.platform == 'darwin':  # macOS
        base = Path.home() / 'Library/Application Support'
    else:  # Linux/Other
        base = Path(os.environ.get('XDG_CONFIG_HOME', Path.home() / '.config'))
    
    app_dir = base / 'AIDebateEngine'
    try:
        app_dir.mkdir(parents=True, exist_ok=True)
    except Exception:
        # Fallback to temp dir if permissions fail everywhere
        app_dir = Path(tempfile.gettempdir()) / 'AIDebateEngine'
        app_dir.mkdir(parents=True, exist_ok=True)
    return app_dir

CONFIG_DIR = _get_app_data_dir()
CONFIG_FILE = str(CONFIG_DIR / "debate_config.sec")

def _encrypt_key(key: str) -> bytes:
    kb = key.encode()
    hk = hashlib.sha256(SALT + kb).digest()
    return base64.b64encode(bytes(b ^ h for b, h in zip(kb, (hk * (len(kb)//32 + 1))[:len(kb)])))

def load_config() -> dict:
    try:
        if os.path.exists(CONFIG_FILE):
            return json.loads(open(CONFIG_FILE, 'rb').read())
    except Exception as e:
        print(f"⚠️ Config load failed: {e}")
    return {}

def save_config(cfg: dict) -> bool:
    try:
        with open(CONFIG_FILE, 'wb') as f:
            f.write(json.dumps(cfg).encode())
        return True
    except Exception as e:
        print(f"❌ Config save failed: {e}")
        return False

# ─────────────────────────────────────────────────────────────────────────────
# MAIN APP
# ─────────────────────────────────────────────────────────────────────────────
class DebateEngine(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("⚖️ AI Debate Engine v2.1")
        self.geometry("950x780")
        self.minsize(800, 650)
        self.configure(fg_color=("gray90", "gray10"))
        
        self.cfg = load_config()
        self.api_key = self.cfg.get("key_enc", "")
        self.debate = {}
        self.memory_buffer = []
        self.is_input_locked = False
        self.timer_job = None
        self.timer_left = 0
        self.ui_queue = queue.Queue()
        self.running = True
        
        print(f"✅ Config directory: {CONFIG_DIR}")
        
        self._setup_ui()
        self._check_api_setup()
        self._process_ui_queue()

    def _get_api_key(self) -> str:
        if self.cfg.get("key_enc"):
            try:
                raw = base64.b64decode(self.cfg["key_enc"])
                return raw.decode("utf-8", errors="ignore")
            except: pass
        return ""

    def _save_api_key(self, key: str):
        self.cfg["key_enc"] = _encrypt_key(key).decode()
        self.api_key = key
        save_config(self.cfg)

    def _setup_ui(self):
        self.grid_rowconfigure(0, weight=0)
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)
        
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.grid(row=0, column=0, sticky="ew", padx=15, pady=(10,5))
        ctk.CTkLabel(hdr, text="⚖️ AI Debate Engine", font=ctk.CTkFont(size=18, weight="bold")).pack(side="left")
        self.elo_lbl = ctk.CTkLabel(hdr, text="", font=ctk.CTkFont(size=14, weight="bold"), text_color="gold")
        self.elo_lbl.pack(side="right")
        self.theme_btn = ctk.CTkButton(hdr, text="🌙/☀️", width=45, command=self._toggle_theme)
        self.theme_btn.pack(side="right", padx=10)
        self._update_elo_ui()
        
        self.main = ctk.CTkFrame(self)
        self.main.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0,10))
        self.main.grid_rowconfigure(0, weight=1)
        self.main.grid_columnconfigure(0, weight=1)
        
        self.v_api = self._build_api_view()
        self.v_menu = self._build_menu_view()
        self.v_setup = self._build_setup_view()
        self.v_debate = self._build_debate_view()
        self.v_history = self._build_history_view()
        self._switch_view(self.v_menu)

    def _toggle_theme(self):
        nxt = "light" if ctk.get_appearance_mode() == "dark" else "dark"
        ctk.set_appearance_mode(nxt)
        self.cfg["theme"] = nxt
        save_config(self.cfg)

    def _update_elo_ui(self):
        elo = self.cfg.get("elo", 1000)
        rank = next(r for m,r in [(1000,"Novice"),(1150,"Apprentice"),(1300,"Strategist"),(1450,"Master"),(float("inf"),"Grandmaster")] if elo < m)
        self.elo_lbl.configure(text=f"⚔️ {elo} ELO | {rank}")

    def _switch_view(self, view):
        for v in [self.v_api, self.v_menu, self.v_setup, self.v_debate, self.v_history]: v.grid_forget()
        view.grid(row=0, column=0, sticky="nsew")

    # ─────────────────────────────────────────────────────────────────────────
    # VIEWS (Identical to previous, kept for completeness)
    # ─────────────────────────────────────────────────────────────────────────
    def _build_api_view(self):
        f = ctk.CTkFrame(self.main)
        ctk.CTkLabel(f, text="🔐 Secure API Setup", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=(20,10))
        ctk.CTkLabel(f, text=f"Config saved to:\n{CONFIG_DIR}", text_color="gray", font=ctk.CTkFont(size=11)).pack()
        self.api_entry = ctk.CTkEntry(f, width=320, placeholder_text="sk-xxxx...", show="*")
        self.api_entry.pack(pady=15)
        ctk.CTkButton(f, text="Save & Continue", width=180, command=lambda: self._validate_api(self.api_entry.get())).pack(pady=5)
        return f

    def _build_menu_view(self):
        f = ctk.CTkFrame(self.main)
        ctk.CTkLabel(f, text="👋 Welcome, Debater", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=(30,10))
        ctk.CTkButton(f, text="▶️ Start New Debate", width=200, height=40, command=lambda: self._switch_view(self.v_setup)).pack(pady=12)
        ctk.CTkButton(f, text="📜 Debate Archive", width=200, height=40, fg_color="gray", hover_color="#555", command=self._load_history).pack(pady=12)
        return f

    def _build_setup_view(self):
        f = ctk.CTkFrame(self.main)
        ctk.CTkLabel(f, text="⚙️ Configure Match", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=(20,10))
        self.name_ent = ctk.CTkEntry(f, width=300, placeholder_text="Your Name")
        self.name_ent.pack(pady=5)
        self.topic_ent = ctk.CTkEntry(f, width=300, placeholder_text="Debate Topic")
        self.topic_ent.pack(pady=5)
        ctk.CTkLabel(f, text="Difficulty", font=ctk.CTkFont(size=12, weight="bold")).pack(pady=(10,0))
        self.diff_box = ctk.CTkComboBox(f, values=["Casual","Standard","Expert"], state="readonly", width=180)
        self.diff_box.set("Standard")
        self.diff_box.pack(pady=5)
        ctk.CTkLabel(f, text="Rounds", font=ctk.CTkFont(size=12, weight="bold")).pack(pady=(10,0))
        self.rounds_box = ctk.CTkComboBox(f, values=["2","3","4","5"], state="readonly", width=100)
        self.rounds_box.set("3")
        self.rounds_box.pack(pady=5)
        ctk.CTkButton(f, text="🚀 Begin", width=150, command=self._start_debate).pack(pady=15)
        ctk.CTkButton(f, text="← Back", width=100, fg_color="gray", command=lambda: self._switch_view(self.v_menu)).pack(pady=5)
        return f

    def _build_debate_view(self):
        f = ctk.CTkFrame(self.main)
        self.hdr_topic = ctk.CTkLabel(f, text="", font=ctk.CTkFont(size=14, weight="bold"))
        self.hdr_topic.pack(fill="x", padx=5, pady=(10,0))
        self.hdr_sides = ctk.CTkLabel(f, text="", text_color="cyan", font=ctk.CTkFont(size=12))
        self.hdr_sides.pack(pady=(5,0))
        self.timer_lbl = ctk.CTkLabel(f, text="⏱️ 01:30", font=ctk.CTkFont(size=14, weight="bold"), text_color="gold")
        self.timer_lbl.pack(pady=5)
        
        self.log_frame = ctk.CTkFrame(f)
        self.log_frame.pack(fill="both", expand=True, padx=5, pady=5)
        self.log_txt = ctk.CTkTextbox(self.log_frame, wrap="word", state="normal", font=ctk.CTkFont(size=13, family="Consolas"))
        self.log_txt.pack(fill="both", expand=True, padx=2, pady=2)
        
        inp = ctk.CTkFrame(f)
        inp.pack(fill="x", padx=5, pady=(0,5))
        self.input_txt = ctk.CTkTextbox(inp, height=55, font=ctk.CTkFont(size=13))
        self.input_txt.pack(side="left", fill="both", expand=True, padx=(5,5), pady=5)
        self.send_btn = ctk.CTkButton(inp, text="Send", width=70, command=self._submit_turn)
        self.send_btn.pack(side="right", padx=5, pady=5)
        
        self.loading_lbl = ctk.CTkLabel(f, text="🤖 Drafting response...", text_color="gray")
        self.loading_lbl.pack(pady=5)
        self.loading_lbl.pack_forget()
        
        self.score_frm = ctk.CTkFrame(f)
        self.score_frm.pack(fill="x", padx=5, pady=5)
        self.score_frm.pack_forget()
        return f

    def _build_history_view(self):
        if hasattr(self, '_hist_scroll'): self._hist_scroll.destroy()
        self._hist_scroll = ctk.CTkScrollableFrame(self.main, label_text="📜 Debate Archive")
        history = self.cfg.get("history", [])
        if not history:
            ctk.CTkLabel(self._hist_scroll, text="No debates recorded.").pack(pady=40)
        else:
            for h in history:
                item = ctk.CTkFrame(self._hist_scroll, fg_color=("gray20", "gray30"), corner_radius=8)
                delta = h.get("elo_delta", 0)
                clr = "green" if delta>0 else "red" if delta<0 else "gray"
                ctk.CTkLabel(item, text=f"📜 {h['topic']}", font=ctk.CTkFont(weight="bold"), anchor="w").pack(fill="x", padx=10, pady=(6,2))
                ctk.CTkLabel(item, text=f"👤 {h['name']} | {h['difficulty']} | {h.get('date','')}", text_color="gray", anchor="w").pack(fill="x", padx=10)
                ctk.CTkLabel(item, text=f"🏅 {delta:+d} ELO | {h.get('winner','?')}", text_color=clr, anchor="w", font=ctk.CTkFont(weight="bold")).pack(fill="x", padx=10, pady=2)
                ctk.CTkButton(item, text="Review", height=28, width=60, command=lambda h=h: self._view_archived(h)).pack(side="right", padx=10, pady=8)
                item.pack(fill="x", padx=10, pady=4)
        ctk.CTkButton(self._hist_scroll, text="← Back", width=100, fg_color="gray", command=lambda: self._switch_view(self.v_menu)).pack(pady=15)
        return self._hist_scroll

    # ─────────────────────────────────────────────────────────────────────────
    # CORE LOGIC
    # ─────────────────────────────────────────────────────────────────────────
    def _check_api_setup(self):
        if not self._get_api_key():
            self._switch_view(self.v_api)

    def _validate_api(self, k):
        k = k.strip()
        if len(k) < 10: return self._show_alert("Invalid API key format.")
        self._save_api_key(k)
        self._switch_view(self.v_menu)

    def _log(self, text, tag="system"):
        self.log_txt.configure(state="normal")
        ts = datetime.now().strftime("%H:%M")
        prefix = {"system":"⚙️","player":"👤","ai":"🤖","judge":"⚖️"}
        colors = {"system":"gray","player":"#2ecc71","ai":"#9b59b6","judge":"#f39c12"}
        self.log_txt.insert("end", f"\n{prefix.get(tag,'')} {ts}\n", tag)
        self.log_txt.tag_config(tag, foreground=colors.get(tag,"black"))
        self.log_txt.insert("end", f"{text}\n{'─'*50}\n")
        self.log_txt.see("end")

    def _add_banner(self, round_num, phase):
        self.log_txt.configure(state="normal")
        self.log_txt.insert("end", f"\n{'='*15} ROUND {round_num}: {phase} {'='*15}\n")
        self.log_txt.see("end")

    def _start_debate(self):
        name = self.name_ent.get().strip()
        topic = self.topic_ent.get().strip()
        diff = self.diff_box.get()
        rounds = int(self.rounds_box.get())
        if not name or not topic: return self._show_alert("Name & topic required.")
        
        sides = ["PRO (FOR)", "CON (AGAINST)"]
        p_side = sides[0] if hash(name+topic)%2==0 else sides[1]
        self.debate = {
            "id": int(time.time()), "name": name, "topic": topic, "difficulty": diff,
            "max_rounds": rounds, "round": 1, "player_side": p_side,
            "ai_side": sides[1] if p_side==sides[0] else sides[0],
            "transcript": []
        }
        self.memory_buffer = []
        self.log_txt.configure(state="normal")
        self.log_txt.delete("1.0","end")
        self.score_frm.pack_forget()
        for w in self.score_frm.winfo_children(): w.destroy()
        self.hdr_topic.configure(text=f"🎙️ {topic}")
        self.hdr_sides.configure(text=f"👤 {name}: {p_side}  🆚  🤖 AI: {self.debate['ai_side']}")
        self._switch_view(self.v_debate)
        self._start_timer()
        self._add_banner(0, "MOTION DEFINITION")
        self._log("AI is defining the motion...", "system")
        self._api_call("Define a clear, unambiguous debate motion. ONLY output the motion.", "motion")

    def _compress_memory(self):
        if len(self.memory_buffer) > 3:
            self.memory_buffer = ["Summary: " + "; ".join(self.memory_buffer[:3])] + self.memory_buffer[3:]
        return "\n".join(self.memory_buffer)

    def _api_call(self, instruction, mode="argument"):
        self.ui_queue.put(("set_loading", True))
        diff_ctx = {"Casual":"Accessible, clear, concise.","Standard":"Professional, structured.","Expert":"Rigorous, precise."}
        sys = (
            f"You are an AI debater ({self.debate['difficulty']} mode). "
            f"Side: {self.debate['ai_side']}. Opponent: {self.debate['player_side']}. NEVER switch sides.\n"
            f"RULES:\n1. Acknowledge opponent's strongest point (1 line).\n"
            f"2. Format:\n🛡️ STEELMAN: ...\n📌 CLAIM: ...\n📖 EVIDENCE: ...\n🔗 LOGIC: ...\n"
            f"3. ~80-120 words total. NO intros/outros.\n4. End with: [MEM: 2-line summary]\n"
            f"CONTEXT:\n{self._compress_memory()}\nTASK: {instruction}"
        )
        
        def worker():
            headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
            payload = {
                "model": "meta-llama/llama-4-scout-17b-16e-instruct",
                "messages": [{"role":"system","content":sys}] + self.debate["transcript"][-5:],
                "temperature": 0.6 if mode=="argument" else 0.1, "max_tokens": 400
            }
            for attempt in range(3):
                try:
                    res = requests.post("https://api.groq.com/openai/v1/chat/completions", headers=headers, json=payload, timeout=25)
                    res.raise_for_status()
                    data = res.json()
                    self.ui_queue.put(("api_ok", data["choices"][0]["message"]["content"].strip(), mode))
                    return
                except Exception as e:
                    if attempt == 2: self.ui_queue.put(("api_err", str(e)))
                    time.sleep(1 * (2**attempt))
        threading.Thread(target=worker, daemon=True).start()

    def _parse_ai(self, text):
        sections = {"STEELMAN":"", "CLAIM":"", "EVIDENCE":"", "LOGIC":""}
        for k in sections:
            m = re.search(rf'(?:{k}|🛡️|📌|📖|🔗)[:\s]*[“"]?\s*(.*?)(?:\n|$)', text, re.I | re.S)
            if m: sections[k] = m.group(1).strip()
        mem = re.search(r'\[MEM[:\s]+(.*?)\]$', text, re.I | re.S)
        if mem: self.memory_buffer.append(mem.group(1).strip())
        
        tags = ["🛡️ STEELMAN", "📌 CLAIM", "📖 EVIDENCE", "🔗 LOGIC"]
        out = []
        for i, t in enumerate(tags):
            if sections.get(list(sections.keys())[i]):
                out.append(f"{t}: {sections[list(sections.keys())[i]]}")
        return "\n".join(out) if out else text

    def _judge_debate(self):
        self.ui_queue.put(("set_loading", True))
        sys = (
            "Impartial judge. Evaluate BOTH sides independently. Score ONLY on:\n"
            "1. Logic 2. Evidence 3. Rebuttal.\n"
            "Output EXACTLY JSON:\n"
            '{"winner": "Player/AI/Tie", "scores": {"lp": int, "la": int, "ep": int, "ea": int, "rp": int, "ra": int}, "reasoning": "string"}'
        )
        def worker():
            headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
            try:
                res = requests.post("https://api.groq.com/openai/v1/chat/completions",
                    headers=headers, json={"model":"meta-llama/llama-4-scout-17b-16e-instruct",
                    "messages":[{"role":"system","content":sys}]+self.debate["transcript"],
                    "temperature":0.1, "max_tokens":300}, timeout=25)
                res.raise_for_status()
                self.ui_queue.put(("judgment", res.json()["choices"][0]["message"]["content"]))
            except Exception as e: self.ui_queue.put(("api_err", f"Judge failed: {e}"))
        threading.Thread(target=worker, daemon=True).start()

    # ─────────────────────────────────────────────────────────────────────────
    # QUEUE PROCESSOR
    # ─────────────────────────────────────────────────────────────────────────
    def _process_ui_queue(self):
        if not self.running or not self.winfo_exists(): return
        try:
            while not self.ui_queue.empty():
                cmd, *args = self.ui_queue.get_nowait()
                if cmd == "set_loading":
                    self.loading_lbl.pack() if args[0] else self.loading_lbl.pack_forget()
                elif cmd == "api_ok":
                    self.loading_lbl.pack_forget()
                    parsed = self._parse_ai(args[0])
                    if args[1] == "motion":
                        self._log(f"📜 OFFICIAL MOTION:\n{args[0]}", "system")
                        self._add_banner(1, "YOUR TURN")
                        self.input_txt.configure(state="normal")
                        self.input_txt.focus()
                    else:
                        self._add_banner(self.debate["round"], f"AI REBUTTAL ({self.debate['ai_side']})")
                        self._log(parsed, "ai")
                        self.debate["transcript"].append({"role":"assistant", "content": args[0]})
                        if self.debate["round"] >= self.debate["max_rounds"]:
                            self._add_banner("END", "JUDGING")
                            self._stop_timer()
                            self._judge_debate()
                        else:
                            self.debate["round"] += 1
                            self._start_timer()
                            self._add_banner(self.debate["round"], "YOUR TURN")
                            self.input_txt.configure(state="normal")
                elif cmd == "judgment":
                    self.loading_lbl.pack_forget()
                    try: self._render_judgment(json.loads(args[0]))
                    except: self._log("⚠️ Judgment parse failed.", "system")
                elif cmd == "api_err":
                    self.loading_lbl.pack_forget()
                    self._show_retry(args[0])
                elif cmd == "log": self._log(args[0], args[1])
        except Exception as e:
            print(f"Queue error: {e}")
        finally:
            self.after(50, self._process_ui_queue)

    def _render_judgment(self, data):
        scores = data.get("scores", {})
        p_avg = sum(scores.get(k, 0) for k in ["lp","ep","rp"]) / 3
        ai_avg = sum(scores.get(k, 0) for k in ["la","ea","ra"]) / 3
        winner = data.get("winner","Tie").lower()
        
        elo = self.cfg.get("elo", 1000)
        diff = self.debate["difficulty"]
        K = {"Casual":12,"Standard":16,"Expert":20}[diff]
        delta = round(((p_avg/ai_avg) * K * 0.8) - K*0.2) if winner=="player" else round((ai_avg/p_avg)*-K*0.8 + K*0.2)
        delta = max(-15, min(15, delta))
        elo += delta
        
        self.cfg["elo"] = elo
        hist_entry = {**self.debate, "elo_delta": delta, "winner": winner.title(), "date": datetime.now().strftime("%Y-%m-%d %H:%M")}
        self.cfg.setdefault("history", []).insert(0, hist_entry)
        save_config(self.cfg)
        self._update_elo_ui()
        
        self._log(f"⚖️ FINAL JUDGMENT\n🏆 Winner: {winner.title()}\n📊 Player Avg: {p_avg:.1f} | AI Avg: {ai_avg:.1f}\n💬 {data.get('reasoning','')}", "judge")
        
        for w in self.score_frm.winfo_children(): w.destroy()
        ctk.CTkLabel(self.score_frm, text="📊 SCORECARD", font=ctk.CTkFont(size=14, weight="bold")).pack()
        fr = ctk.CTkFrame(self.score_frm)
        fr.pack(fill="x", padx=10, pady=5)
        ctk.CTkLabel(fr, text=f"🧠 Logic: P:{scores.get('lp',5)} | AI:{scores.get('la',5)}").pack(side="left", padx=8)
        ctk.CTkLabel(fr, text=f"📚 Evidence: P:{scores.get('ep',5)} | AI:{scores.get('ea',5)}").pack(side="left", padx=8)
        ctk.CTkLabel(fr, text=f"⚔️ Rebuttal: P:{scores.get('rp',5)} | AI:{scores.get('ra',5)}").pack(side="left", padx=8)
        ctk.CTkLabel(fr, text=f"📈 ELO: {elo} ({delta:+d})", text_color="green" if delta>=0 else "red", font=ctk.CTkFont(weight="bold")).pack(side="right", padx=10)
        ctk.CTkButton(self.score_frm, text="🔄 New Match", command=lambda: self._switch_view(self.v_setup)).pack(pady=8)
        self.score_frm.pack(fill="x", padx=5, pady=5)

    # ─────────────────────────────────────────────────────────────────────────
    # TIMER & INPUT
    # ─────────────────────────────────────────────────────────────────────────
    def _start_timer(self):
        self.timer_left = 90
        self.is_input_locked = False
        self.input_txt.configure(state="normal")
        self.send_btn.configure(state="normal")
        self._update_timer_display()
        def tick():
            if not self.winfo_exists() or not self.running: return
            if self.timer_left > 0 and not self.is_input_locked:
                self.timer_left -= 1
                self._update_timer_display()
                if self.timer_left == 30: self.timer_lbl.configure(text_color="#e67e22")
                if self.timer_left <= 10: self.timer_lbl.configure(text_color="#c0392b")
                self.timer_job = self.after(1000, tick)
            elif self.timer_left == 0 and not self.is_input_locked:
                self._enforce_timeout()
        self.timer_job = self.after(1000, tick)

    def _stop_timer(self):
        if self.timer_job: self.after_cancel(self.timer_job)
        self.timer_lbl.configure(text_color="gold", text="⏱️ COMPLETE")

    def _update_timer_display(self):
        m, s = divmod(self.timer_left, 60)
        self.timer_lbl.configure(text=f"⏱️ {m:02d}:{s:02d}")

    def _enforce_timeout(self):
        self.is_input_locked = True
        self.input_txt.configure(state="disabled")
        self.send_btn.configure(state="disabled")
        self._log("⏳ Time expired. Turn skipped.", "system")
        self._api_call("Time expired. Continue your argument concisely.", "argument")

    def _submit_turn(self):
        if self.is_input_locked: return
        text = self.input_txt.get("1.0", "end-1c").strip()
        if len(text) < 10: return self._show_alert("Argument too short (min 10 chars).")
        self._add_banner(self.debate["round"], f"YOUR TURN ({self.debate['player_side']})")
        self._log(text, "player")
        self.debate["transcript"].append({"role":"user", "content": text})
        self.input_txt.delete("1.0","end")
        self.input_txt.configure(state="disabled")
        self.send_btn.configure(state="disabled")
        self.is_input_locked = True
        self._stop_timer()
        self._api_call(f"Opponent said: '{text}'. Respond strictly using format.", "argument")

    # ─────────────────────────────────────────────────────────────────────────
    # UX HELPERS
    # ─────────────────────────────────────────────────────────────────────────
    def _show_alert(self, msg):
        t = ctk.CTkToplevel(self)
        t.title("⚠️ Notice")
        t.geometry("300x120")
        t.transient(self)
        ctk.CTkLabel(t, text=msg, wraplength=250).pack(pady=(15,10))
        ctk.CTkButton(t, text="OK", command=t.destroy).pack(pady=5)

    def _show_retry(self, err):
        t = ctk.CTkToplevel(self)
        t.title("🔄 Connection Issue")
        t.geometry("350x160")
        t.transient(self)
        ctk.CTkLabel(t, text=f"API Error:\n{err}\nRetry or skip?", wraplength=300).pack(pady=(10,5))
        ctk.CTkButton(t, text="Retry", command=lambda: (t.destroy(), self._log("Retrying...", "system"), self._api_call("Retry last request.", "argument"))).pack(side="left", padx=20)
        ctk.CTkButton(t, text="Skip", command=lambda: (t.destroy(), self._log("⏭️ Skipped.", "system"), self._api_call("Opponent skipped. Proceed.", "argument"))).pack(side="right", padx=20)

    def _load_history(self): self._switch_view(self.v_history)

    def _view_archived(self, h):
        self._switch_view(self.v_debate)
        self.hdr_topic.configure(text=f"📜 {h['topic']}")
        self.hdr_sides.configure(text=f"👤 {h['name']} vs AI | {h['difficulty']}")
        self.timer_lbl.configure(text="📜 COMPLETE")
        self.log_txt.configure(state="normal")
        self.log_txt.delete("1.0","end")
        self.score_frm.pack_forget()
        self._log("Archived debate loaded. (Full transcript storage optional)", "system")
        self.input_txt.configure(state="disabled")
        self.send_btn.configure(state="disabled")

    def _on_close(self):
        self.running = False
        if self.timer_job: self.after_cancel(self.timer_job)
        self.destroy()

if __name__ == "__main__":
    ctk.set_default_color_theme("blue")
    ctk.set_appearance_mode(load_config().get("theme", "dark"))
    app = DebateEngine()
    app.protocol("WM_DELETE_WINDOW", app._on_close)
    app.mainloop()