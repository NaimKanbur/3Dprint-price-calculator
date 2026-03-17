import sys
import os
import subprocess
import threading
import math
import tkinter as tk
from tkinter import filedialog, messagebox

# --- KÜTÜPHANE KONTROLÜ ---
try:
    import customtkinter as ctk
    from PIL import Image, ImageTk
    import trimesh
    import numpy as np
except ImportError as e:
    import tkinter.messagebox
    root = tk.Tk(); root.withdraw()
    tkinter.messagebox.showerror("Eksik", f"Hata: {e}\n\nLütfen yükleyin:\npip install customtkinter pillow trimesh numpy scipy")
    sys.exit()

# --- AYARLAR ---
ctk.set_appearance_mode("Light")
ctk.set_default_color_theme("green")

APP_NAME = "PAPRIKA 3D"
VERSIYON = "v72.0 (Final Design)"

# --- RENKLER (SENİN İSTEDİĞİN GİBİ) ---
C_BTN_FILE = "#34495e"   # Koyu Gri/Mavi
C_BTN_CALC = "#27ae60"   # ZÜMRÜT YEŞİLİ (İstediğin Renk)
C_BTN_HOVER = "#2ecc71"  # Parlak Yeşil
C_ACCENT    = "#27ae60"

# --- SİSTEM ---
SLICER_DIR = r"C:\Program Files\Prusa3D\PrusaSlicer"
SLICER_PATH = os.path.join(SLICER_DIR, "prusa-slicer-console.exe")
if not os.path.exists(SLICER_PATH): SLICER_PATH = os.path.join(SLICER_DIR, "prusa-slicer.exe")

MALZEMELER = {
    "PLA":      {"fiyat": 580.0, "yogunluk": 1.24, "max_vol": 22, "flow": 0.98}, 
    "PETG":     {"fiyat": 650.0, "yogunluk": 1.27, "max_vol": 18, "flow": 0.95},
    "ABS":      {"fiyat": 700.0, "yogunluk": 1.04, "max_vol": 20, "flow": 0.95},
    "TPU":      {"fiyat": 1100.0,"yogunluk": 1.21, "max_vol": 3.5, "flow": 1.00},
}

# --- FİNANSAL DEĞİŞKENLER (HATASIZ) ---
ELEKTRIK_SAAT = 2.0
AMORTISMAN_SAAT = 10.0
MAKINE_SAAT_TOPLAM = ELEKTRIK_SAAT + AMORTISMAN_SAAT
BASLATMA_UCRETI = 20.0
PAKETLEME_UCRETI = 25.0
KARGO_UCRETI = 115.0     # <-- Buraya eklendi, hata vermeyecek.
RISK_PAYI_ORANI = 1.10
KAR_MARJI_YUZDE = 100
HAZIRLIK_SURESI_SN = 370
WEIGHT_CALIBRATION = 0.77

class PaprikaApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title(f"{APP_NAME} {VERSIYON}")
        self.geometry("1100x700")
        self.configure(fg_color="#F5F7FA")
        
        self.stl_path = ""
        self.animation_running = True
        self.pulse_step = 0
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ================= SOL PANEL =================
        self.sidebar = ctk.CTkFrame(self, width=320, corner_radius=0, fg_color="#FFFFFF")
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_rowconfigure(10, weight=1)

        # Logo
        self.logo_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        self.logo_frame.grid(row=0, column=0, pady=(30, 20), padx=20)
        try:
            script_dir = os.path.dirname(os.path.abspath(__file__))
            logo_path = os.path.join(script_dir, "logo.png")
            if os.path.exists(logo_path):
                pil_img = Image.open(logo_path)
                pil_img.thumbnail((220, 100))
                self.logo_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=pil_img.size)
                ctk.CTkLabel(self.logo_frame, text="", image=self.logo_img).pack()
            else:
                ctk.CTkLabel(self.logo_frame, text="🌶️ PAPRIKA 3D", font=("Segoe UI", 28, "bold"), text_color=C_ACCENT).pack()
        except:
            ctk.CTkLabel(self.logo_frame, text="PAPRIKA 3D", font=("Segoe UI", 28, "bold"), text_color=C_ACCENT).pack()

        # Dosya Seç
        self.btn_file = ctk.CTkButton(self.sidebar, text="📂 DOSYA SEÇ", command=self.dosya_sec, 
                                      font=("Segoe UI", 14, "bold"), height=50, 
                                      fg_color=C_BTN_FILE, text_color="white", hover_color="#2c3e50")
        self.btn_file.grid(row=1, column=0, padx=20, pady=10, sticky="ew")
        self.lbl_filename = ctk.CTkLabel(self.sidebar, text="Seçilmedi", text_color="gray")
        self.lbl_filename.grid(row=2, column=0)

        # Önizleme Butonu (AYRI PENCERE - HIZLI)
        self.btn_preview = ctk.CTkButton(self.sidebar, text="🔍 3D İNCELE (PENCERE)", command=self.onizle, 
                                         fg_color="transparent", text_color="#555", hover_color="#EEE", 
                                         height=25, state="disabled", border_width=1, border_color="#DDD")
        self.btn_preview.grid(row=3, column=0, pady=(0, 20))

        # Ayarlar Kartı
        self.settings_card = ctk.CTkFrame(self.sidebar, fg_color="#FAFAFA", corner_radius=15, border_width=1, border_color="#EEE")
        self.settings_card.grid(row=4, column=0, padx=20, pady=10, sticky="ew")

        self.add_label(self.settings_card, "MALZEME")
        self.opt_mat = ctk.CTkOptionMenu(self.settings_card, values=list(MALZEMELER.keys()), fg_color="white", text_color="#333")
        self.opt_mat.pack(fill="x", padx=15, pady=5)

        self.add_label(self.settings_card, "DOLULUK (%)")
        inf_row = ctk.CTkFrame(self.settings_card, fg_color="transparent")
        inf_row.pack(fill="x", padx=10)
        self.slider_inf = ctk.CTkSlider(inf_row, from_=0, to=100, number_of_steps=100, command=self.slider_event, progress_color=C_ACCENT)
        self.slider_inf.set(15)
        self.slider_inf.pack(side="left", expand=True)
        self.entry_inf = ctk.CTkEntry(inf_row, width=45, justify="center")
        self.entry_inf.insert(0, "15")
        self.entry_inf.pack(side="right", padx=5)

        grid_row = ctk.CTkFrame(self.settings_card, fg_color="transparent")
        grid_row.pack(fill="x", padx=10, pady=15)
        
        f1 = ctk.CTkFrame(grid_row, fg_color="transparent"); f1.pack(side="left", expand=True)
        ctk.CTkLabel(f1, text="DUVAR", font=("Segoe UI", 10, "bold"), text_color="#999").pack()
        self.entry_duvar = ctk.CTkEntry(f1, width=60, justify="center"); self.entry_duvar.insert(0, "3"); self.entry_duvar.pack()

        f2 = ctk.CTkFrame(grid_row, fg_color="transparent"); f2.pack(side="right", expand=True)
        ctk.CTkLabel(f2, text="KATMAN", font=("Segoe UI", 10, "bold"), text_color="#999").pack()
        self.entry_katman = ctk.CTkEntry(f2, width=60, justify="center"); self.entry_katman.insert(0, "0.2"); self.entry_katman.pack()

        self.switch_sup = ctk.CTkSwitch(self.settings_card, text="DESTEK (Support)", progress_color=C_ACCENT)
        self.switch_sup.pack(pady=15)

        # Hesapla Butonu (YEŞİL & ANİMASYONLU)
        self.btn_run = ctk.CTkButton(self.sidebar, text="🔥 HESAPLA", command=self.baslat, 
                                     height=60, font=("Segoe UI", 16, "bold"), 
                                     fg_color=C_BTN_CALC, hover_color=C_BTN_HOVER)
        self.btn_run.grid(row=11, column=0, padx=20, pady=20, sticky="ew")

        # ================= SAĞ PANEL =================
        self.main_area = ctk.CTkFrame(self, fg_color="transparent")
        self.main_area.grid(row=0, column=1, sticky="nsew", padx=30, pady=30)
        self.main_area.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(self.main_area, text="ÜRETİM RAPORU", font=("Segoe UI", 32, "bold"), text_color="#333").pack(pady=(40, 30))

        # Sonuçlar
        self.results_frame = ctk.CTkFrame(self.main_area, fg_color="transparent")
        self.results_frame.pack(fill="x", pady=20)
        
        self.res_sure = self.create_card(self.results_frame, "⏱️ SÜRE", "--:--")
        self.res_gram = self.create_card(self.results_frame, "⚖️ AĞIRLIK", "-- gr")
        self.res_ham = self.create_card(self.results_frame, "📦 HAM MALİYET", "-- TL")

        # Fiyat Kutusu
        self.price_box = ctk.CTkFrame(self.main_area, fg_color="white", corner_radius=20, border_width=2, border_color=C_ACCENT)
        self.price_box.pack(pady=40, fill="x", ipady=20)
        
        ctk.CTkLabel(self.price_box, text="SATIŞ FİYATI", font=("Segoe UI", 14, "bold"), text_color="gray").pack(pady=(20, 5))
        self.lbl_fiyat = ctk.CTkLabel(self.price_box, text="0.00 TL", font=("Segoe UI", 70, "bold"), text_color=C_ACCENT)
        self.lbl_fiyat.pack()
        self.lbl_detay = ctk.CTkLabel(self.price_box, text=f"Kargo ({KARGO_UCRETI} TL) Dahil Toplam: 0.00 TL", font=("Segoe UI", 16), text_color="#555")
        self.lbl_detay.pack(pady=(0, 20))

        self.status_bar = ctk.CTkLabel(self.main_area, text="Sistem Hazır", font=("Segoe UI", 12), text_color="gray")
        self.status_bar.pack(side="bottom", anchor="e")
        
        self.animate_button()

    # --- YARDIMCILAR ---
    def add_label(self, parent, text):
        ctk.CTkLabel(parent, text=text, font=("Segoe UI", 10, "bold"), text_color="#AAA").pack(anchor="w", padx=15, pady=(10, 0))

    def create_card(self, parent, title, val):
        f = ctk.CTkFrame(parent, fg_color="white", corner_radius=15)
        f.pack(side="left", fill="both", expand=True, padx=5)
        ctk.CTkLabel(f, text=title, font=("Segoe UI", 11, "bold"), text_color="#999").pack(pady=(10,0))
        l = ctk.CTkLabel(f, text=val, font=("Segoe UI", 20, "bold"), text_color="#333")
        l.pack(pady=(0, 10))
        return l

    def animate_button(self):
        if not self.animation_running: return
        self.pulse_step += 0.1
        intensity = (math.sin(self.pulse_step) + 1) / 2
        border_w = 2 + int(intensity * 3)
        self.btn_run.configure(border_width=border_w, border_color="#A5D6A7")
        self.after(50, self.animate_button)

    def slider_event(self, value):
        self.entry_inf.delete(0, "end"); self.entry_inf.insert(0, str(int(value)))

    def dosya_sec(self):
        f = filedialog.askopenfilename(filetypes=[("STL", "*.stl")])
        if f:
            self.stl_path = f
            self.lbl_filename.configure(text=os.path.basename(f))
            self.btn_preview.configure(state="normal", fg_color="#FFF", border_width=1, border_color="#CCC")
            self.set_status("Dosya seçildi.")

    def onizle(self):
        if not self.stl_path: return
        # Ayrı Pencerede Aç (Donma Yok)
        threading.Thread(target=lambda: trimesh.load(self.stl_path).show(), daemon=True).start()

    def baslat(self):
        if not self.stl_path:
            self.set_status("Lütfen dosya seçin!", True)
            return
        
        self.btn_run.configure(state="disabled", text="⏳ HESAPLANIYOR...", fg_color="#999")
        self.set_status("İşleniyor...")
        threading.Thread(target=self.motor, daemon=True).start()

    def set_status(self, msg, is_error=False):
        self.status_bar.configure(text=msg, text_color="red" if is_error else "gray")
        if is_error: messagebox.showerror("Hata", msg)

    def motor(self):
        try:
            mat = MALZEMELER[self.opt_mat.get()]
            doluluk = int(self.slider_inf.get())
            duvar = self.entry_duvar.get()
            katman = self.entry_katman.get()
            destek = 'e' if self.switch_sup.get() == 1 else 'h'
            desen = "rectilinear" if doluluk >= 99 else "honeycomb"

            base = os.path.dirname(self.stl_path) if self.stl_path else os.getcwd()
            ini = os.path.join(base, 'paprika_temp.ini')
            opt = os.path.join(base, 'paprika_temp.stl')
            gcode = os.path.join(base, 'paprika_temp.gcode')

            mesh = trimesh.load(self.stl_path)
            try:
                poses, _ = mesh.compute_stable_poses(n_samples=1)
                if len(poses) > 0: mesh.apply_transform(poses[0])
            except: pass
            
            c = (mesh.bounds[0] + mesh.bounds[1]) / 2
            mesh.apply_translation([-c[0], -c[1], -mesh.bounds[0][2]])
            mesh.export(opt)
            
            if any(x > 256 for x in mesh.extents): raise Exception("Sığmıyor!")

            cfg = {
                "bed_shape": "0x0,256x0,256x256,0x256", "max_print_height": "256",
                "nozzle_diameter": "0.4", "filament_diameter": "1.75", "gcode_flavor": "marlin",
                "perimeter_generator": "arachne", "use_relative_e_distances": "1",
                "layer_gcode": ";LAYER_CHANGE\\nG92 E0", "start_gcode": "G28\\nG92 E0", "end_gcode": "M104 S0",
                "filament_density": str(mat['yogunluk']), "filament_max_volumetric_speed": str(mat['max_vol']),
                "extrusion_multiplier": str(mat['flow']), "temperature": "220",
                "retract_length": "0.8", "retract_speed": "30", "deretract_speed": "30", "retract_lift": "0.4",
                "layer_height": str(katman), "fill_density": f"{doluluk}%", "perimeters": str(duvar), "fill_pattern": desen,
                "top_solid_layers": "4", "bottom_solid_layers": "3",
                "perimeter_speed": "230", "external_perimeter_speed": "200", "infill_speed": "230",
                "solid_infill_speed": "230", "top_solid_infill_speed": "200", "support_material_speed": "150",
                "travel_speed": "500", "first_layer_speed": "50", 
                "machine_max_acceleration_x": "20000", "machine_max_acceleration_y": "20000",
                "machine_max_acceleration_z": "500", "machine_max_acceleration_e": "5000",
                "default_acceleration": "10000", "slow_down_layer_time": "4", "min_print_speed": "15",
                "support_material": "1" if destek == 'e' else "0", "support_material_auto": "1",
                "support_material_threshold": "30", "support_material_buildplate_only": "1", 
                "support_style": "organic", "machine_limits_usage": "time_estimate_only", 
                "remaining_times": "1", "silent_mode": "0"
            }
            
            with open(ini, 'w', encoding='utf-8') as f:
                for k,v in cfg.items(): f.write(f"{k} = {v}\n")

            si = subprocess.STARTUPINFO(); si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            cmd = [SLICER_PATH, "--gcode", "--load", ini, "--output", gcode, opt]
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, startupinfo=si, timeout=120)

            gram = 0.0; sure_sn = 0
            if os.path.exists(gcode):
                with open(gcode, "r", encoding="latin-1") as f:
                    for l in f:
                        if "; filament used [g]" in l:
                            try: gram = float(l.split("=")[1].strip())
                            except: pass
                        if l.startswith("M73") and "R" in l:
                            try: sure_sn = max(sure_sn, int(l.split("R")[1].split()[0]) * 60)
                            except: pass
                        if "estimated time" in l:
                            try:
                                p = re.findall(r'(\d+)([dhms])', l); tmp=0
                                for v,u in p: tmp += int(v)*({'d':86400,'h':3600,'m':60,'s':1}[u])
                                sure_sn = max(sure_sn, tmp)
                            except: pass
            
            if sure_sn == 0: raise Exception(f"Slicer Hatası:\n{proc.stdout[-200:]}")

            gram *= WEIGHT_CALIBRATION
            sure_sn += HAZIRLIK_SURESI_SN
            final_saat = sure_sn / 3600
            
            ham = (gram/1000)*mat['fiyat']*RISK_PAYI_ORANI + (sure_sn/3600)*MAKINE_SAAT_TOPLAM + BASLATMA_UCRETI + PAKETLEME_UCRETI
            satis = ham * (1 + KAR_MARJI_YUZDE/100)
            toplam = satis + KARGO_UCRETI

            for f in [ini, opt, gcode]: 
                if os.path.exists(f): os.remove(f)

            self.after(0, lambda: self.guncelle_sonuc(gram, sure_sn, ham, satis, toplam))

        except Exception as e:
            self.after(0, lambda: self.set_status(f"Hata: {e}", True))
            self.after(0, self.reset_ui)

    def guncelle_sonuc(self, g, s, h, sa, t):
        self.res_sure.configure(text=f"{int(s//3600)}sa {int((s%3600)//60)}dk")
        self.res_gram.configure(text=f"{round(g,2)} gr")
        self.res_ham.configure(text=f"{round(h,2)} TL")
        self.lbl_fiyat.configure(text=f"{round(sa,2)} TL")
        self.lbl_toplam.configure(text=f"{round(t,2)} TL")
        self.set_status("Hesaplama Tamamlandı ✅")
        self.reset_ui()
        
        try:
            csv_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Paprika_Gecmis_Fiyatlar.csv")
            exist = os.path.exists(csv_path)
            with open(csv_path, 'a', newline='', encoding='utf-8-sig') as f:
                w = csv.writer(f, delimiter=';')
                if not exist: w.writerow(["Tarih", "Dosya", "Malzeme", "Gram", "Sure", "Satis", "Toplam"])
                w.writerow([datetime.now().strftime("%d.%m %H:%M"), os.path.basename(self.stl_path), self.opt_mat.get(), round(g,2), f"{int(s//3600)}:{int((s%3600)//60)}", round(sa,2), round(t,2)])
        except: pass

    def reset_ui(self):
        self.btn_run.configure(state="normal", text="🔥 HESAPLA")

    def on_closing(self):
        self.animation_running = False
        self.destroy()

if __name__ == "__main__":
    app = PaprikaApp()
    app.mainloop()