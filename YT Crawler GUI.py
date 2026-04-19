import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import pandas as pd
from serpapi import GoogleSearch
import re
import threading
import queue
from PIL import Image, ImageTk

# --- CONFIGURATION ---
# IMPORTANT: Replace the path below with the actual path to YOUR image file.
# Windows example: r"C:\Users\YourName\images\youtube_logo.png"
# macOS/Linux example: "/home/yourname/images/youtube_logo.png"
BACKGROUND_IMAGE_PATH = r"C:\Users\vaibhav.s1\Downloads\vecteezy_youtube-logo-png-youtube-icon-transparent_18930572.png"

# --- COLOR PALETTE ---
YOUTUBE_RED = "#FF0000"
YOUTUBE_DARK_GRAY = "#282828"
# NOTE: Renamed YOUTUBE_WHITE to a more descriptive name based on the color code
YOUTUBE_TEXT_GREEN = "#0EEC6A" 
YOUTUBE_LIGHTER_GRAY = "#3d3d3d" # For entry backgrounds

# --- CORE SCRIPT LOGIC (Unchanged) ---
COLUMN_ORDER = [
    "project_id", "XID", "Project Name", "Search Query( Concatened Names)",
    "Channel Name", "Duration", "Video Title", "Date Uploaded", "Videos Link"
]
COMPETITOR_LIST = [
    "magic bricks", "housed", "housiey", "proptiger", "property wala.com",
    "zrics.com", "regrob.com", "housing.com", "square yard", "no broker",
    "makaan", "olx", "quikr", "bricksbybricks", "homesfy", "roof and floor",
    "commonfloor", "indiaproperty", "99Acers.com", "99Acers", "Housing Tiger"
]
PHONE_REGEX = re.compile(
    r'(\d{3}[-\.\s]??\d{3}[-\.\s]??\d{4}|\(\d{3}\)\s*\d{3}[-\.\s]??\d{4}|\d{5})'
)

# HELPER FUNCTIONS and MAIN PROCESSING LOGIC (Unchanged from previous version)
def is_competitor(title, channel_name):
    lower_title = title.lower(); lower_channel = channel_name.lower()
    for competitor in COMPETITOR_LIST:
        if competitor in lower_title or competitor in lower_channel: return True
    return False

def duration_in_seconds(duration_str):
    if not duration_str: return 0
    parts = duration_str.split(":")
    try:
        if len(parts) == 3: return int(parts[0])*3600 + int(parts[1])*60 + int(parts[2])
        elif len(parts) == 2: return int(parts[0])*60 + int(parts[1])
        elif len(parts) == 1: return int(parts[0])
    except ValueError: return 0
    return 0

def save_dataframe_to_excel(df, output_filename, log_queue):
    try:
        df_to_save = df[COLUMN_ORDER]
        df_to_save.to_excel(output_filename, index=False)
        log_queue.put(f"✅ Success! Data saved to {output_filename}")
        return True
    except Exception as e:
        log_queue.put(f"❌ CRITICAL ERROR: Could not save file. Error: {e}")
        return False

def run_processing(api_key, input_file, output_file, log_queue, results_queue):
    try:
        log_queue.put("--- Starting Process ---")
        if not api_key:
            log_queue.put("❌ ERROR: SerpApi API key is missing."); return
        try:
            df = pd.read_excel(input_file)
            log_queue.put(f"✔️ Loaded input file: {input_file}")
        except Exception as e:
            log_queue.put(f"❌ ERROR: Could not read Excel file. Error: {e}"); return
        all_results = []
        try:
            for index, row in df.iterrows():
                project_id = row.get("project_id", ""); xid = row.get("XID", "")
                project_name = row.get("Project Name", ""); search_query = row.get("Concatened Names", "")
                log_queue.put(f"\n[{index + 1}/{len(df)}] Searching: {search_query}")
                if not isinstance(search_query, str) or not search_query.strip():
                    log_queue.put("  → Skipped (empty query)"); continue
                params = {"engine": "youtube", "search_query": search_query, "api_key": api_key}
                try:
                    search = GoogleSearch(params)
                    results = search.get_dict()
                    if "error" in results:
                        error_message = results['error']
                        log_queue.put(f"  → SerpApi Error: {error_message}")
                        if "Your monthly search limit is reached" in error_message:
                            log_queue.put("🚫 API limit reached. Stopping script."); break
                        continue
                    for video in results.get("video_results", []):
                        video_title=video.get("title", ""); channel_name=video.get("channel", {}).get("name", "")
                        if video.get("rich_snippet", {}).get("name") == "Shorts": continue
                        if duration_in_seconds(video.get("length", "")) < 10: continue
                        if project_name.lower() not in video_title.lower(): continue
                        if PHONE_REGEX.search(video_title): continue
                        if is_competitor(video_title, channel_name): continue
                        log_queue.put(f"    ✅ VALID: {video_title}")
                        result_data = {
                            "project_id": project_id, "XID": xid, "Project Name": project_name,
                            "Search Query( Concatened Names)": search_query, "Channel Name": channel_name,
                            "Duration": video.get("length", ""), "Video Title": video_title,
                            "Date Uploaded": video.get("published_date", ""), "Videos Link": video.get("link", "")
                        }
                        all_results.append(result_data); results_queue.put(result_data)
                except Exception as e:
                    log_queue.put(f"  ❌ Error during search: {e}. Moving to next item.")
        finally:
            log_queue.put("\n--- Script finished or was interrupted. ---")
            if all_results:
                log_queue.put(f"\n💾 Automatically saving {len(all_results)} videos...")
                results_df = pd.DataFrame(all_results)
                save_dataframe_to_excel(results_df, output_file, log_queue)
            else:
                log_queue.put("🟡 No results to save.")
    except Exception as e:
        log_queue.put(f"\n--- A CRITICAL ERROR OCCURRED ---\nERROR: {e}")
    finally:
        log_queue.put(None)

# --- TKINTER GUI APPLICATION ---
class Application(tk.Frame):
    def __init__(self, master=None):
        super().__init__(master, bg=YOUTUBE_DARK_GRAY)
        self.master = master
        self.master.title("YouTube Video Scraper")
        self.master.geometry("1200x800")
        self.master.configure(bg=YOUTUBE_DARK_GRAY)

        self.log_queue = queue.Queue()
        self.results_queue = queue.Queue()
        self.displayed_results = []
        
        self.bg_image_tk = None
        self._setup_background()
        self._setup_styles()
        self.create_widgets()
        self.process_queues()
        self.master.bind("<Configure>", self._resize_background)

    def _setup_background(self):
        self.background_label = tk.Label(self.master, bg=YOUTUBE_DARK_GRAY)
        self.background_label.place(x=0, y=0, relwidth=1, relheight=1)
        self.background_label.lower() 
        try:
            self.original_image = Image.open(BACKGROUND_IMAGE_PATH)
        except FileNotFoundError:
            messagebox.showwarning("Image Not Found", f"Could not find background image at:\n{BACKGROUND_IMAGE_PATH}")
            self.original_image = None
        except Exception as e:
            messagebox.showerror("Image Error", f"Failed to load image. Error: {e}")
            self.original_image = None
        
        if self.original_image:
            self._resize_background()

    def _resize_background(self, event=None):
        if not hasattr(self, 'original_image') or not self.original_image:
            return

        win_width = self.master.winfo_width()
        win_height = self.master.winfo_height()
        
        if win_width <= 1 or win_height <= 1: return

        img_width, img_height = self.original_image.size
        ratio = min(win_width / img_width, win_height / img_height)
        new_size = (int(img_width * ratio), int(img_height * ratio))
        
        resized_img = self.original_image.resize(new_size, Image.LANCZOS)
        
        alpha = resized_img.convert('RGBA').split()[-1]
        alpha = alpha.point(lambda p: p * 0.15)
        resized_img.putalpha(alpha)

        self.bg_image_tk = ImageTk.PhotoImage(resized_img)
        self.background_label.config(image=self.bg_image_tk)
    
    def _setup_styles(self):
        style = ttk.Style(self.master)
        style.theme_use("clam")
        style.configure(".", background=YOUTUBE_DARK_GRAY, foreground=YOUTUBE_TEXT_GREEN, fieldbackground=YOUTUBE_LIGHTER_GRAY, borderwidth=0)
        style.map(".", background=[("active", YOUTUBE_LIGHTER_GRAY)])
        style.configure("TButton", padding=6, relief="flat", font=('Helvetica', 10, 'bold'))
        style.map("TButton", foreground=[('!disabled', '#FFFFFF')], background=[('!disabled', YOUTUBE_RED), ('disabled', YOUTUBE_LIGHTER_GRAY)])
        style.configure("TLabel", font=('Helvetica', 10))
        style.configure("TFrame", background=YOUTUBE_DARK_GRAY)
        style.configure("TLabelframe", background=YOUTUBE_DARK_GRAY, bordercolor=YOUTUBE_LIGHTER_GRAY)
        style.configure("TLabelframe.Label", foreground=YOUTUBE_TEXT_GREEN, background=YOUTUBE_DARK_GRAY, font=('Helvetica', 12, 'bold'))
        
        # --- MODIFIED: Treeview Style for Readability ---
        style.configure("Treeview", 
                        rowheight=25, 
                        font=('Helvetica', 9),
                        background=YOUTUBE_DARK_GRAY,      # Background of the treeview area
                        fieldbackground=YOUTUBE_DARK_GRAY, # Default background for data rows
                        foreground=YOUTUBE_TEXT_GREEN)     # Default text color for data rows
        
        style.configure("Treeview.Heading", background=YOUTUBE_LIGHTER_GRAY, foreground=YOUTUBE_TEXT_GREEN, font=('Helvetica', 10, 'bold'), relief="flat")
        style.map("Treeview.Heading", background=[('active', YOUTUBE_RED)])
        style.layout("Treeview", [('Treeview.treearea', {'sticky': 'nswe'})]) # Remove borders

    def create_widgets(self):
        self.pack(fill="both", expand=True, padx=20, pady=20)
        
        main_content_frame = ttk.Frame(self)
        main_content_frame.pack(fill="both", expand=True)

        input_frame = ttk.LabelFrame(main_content_frame, text="Configuration", padding="15")
        input_frame.pack(fill="x", expand=False, pady=(0, 10))
        ttk.Label(input_frame, text="SerpApi API Key:").grid(row=0, column=0, sticky="w", pady=5, padx=5)
        self.api_key_entry = ttk.Entry(input_frame, width=60, font=('Helvetica', 10))
        self.api_key_entry.grid(row=0, column=1, columnspan=2, sticky="ew", padx=5)

        ttk.Label(input_frame, text="Input Excel File:").grid(row=1, column=0, sticky="w", pady=5, padx=5)
        self.input_file_entry = ttk.Entry(input_frame, state="readonly")
        self.input_file_entry.grid(row=1, column=1, sticky="ew", padx=5)
        self.browse_input_btn = ttk.Button(input_frame, text="Browse...", command=self.browse_input_file)
        self.browse_input_btn.grid(row=1, column=2, sticky="ew", padx=5)
        
        ttk.Label(input_frame, text="Auto-Save Output File:").grid(row=2, column=0, sticky="w", pady=5, padx=5)
        self.output_file_entry = ttk.Entry(input_frame, state="readonly")
        self.output_file_entry.grid(row=2, column=1, sticky="ew", padx=5)
        self.browse_output_btn = ttk.Button(input_frame, text="Save As...", command=self.browse_output_file)
        self.browse_output_btn.grid(row=2, column=2, sticky="ew", padx=5)
        input_frame.columnconfigure(1, weight=1)

        control_frame = ttk.Frame(main_content_frame)
        control_frame.pack(fill="x", pady=10)
        self.start_button = ttk.Button(control_frame, text="START PROCESSING", command=self.start_processing, style="TButton")
        self.start_button.pack(pady=5)
        
        paned_window = ttk.PanedWindow(main_content_frame, orient=tk.VERTICAL)
        paned_window.pack(fill="both", expand=True)

        results_frame = ttk.LabelFrame(paned_window, text="Results", padding="10")
        paned_window.add(results_frame, weight=3)
        self.download_button = ttk.Button(results_frame, text="Download Displayed Results", command=self.download_results, state="disabled")
        self.download_button.pack(anchor="ne", pady=5, padx=5)
        self.results_tree = ttk.Treeview(results_frame, columns=COLUMN_ORDER, show="headings")
        vsb = ttk.Scrollbar(results_frame, orient="vertical", command=self.results_tree.yview)
        hsb = ttk.Scrollbar(results_frame, orient="horizontal", command=self.results_tree.xview)
        self.results_tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        vsb.pack(side='right', fill='y'); hsb.pack(side='bottom', fill='x')
        self.results_tree.pack(fill="both", expand=True)
        
        # --- NEW: Configure tags for alternating row colors ---
        self.results_tree.tag_configure('oddrow', 
                                        background=YOUTUBE_LIGHTER_GRAY, 
                                        foreground=YOUTUBE_TEXT_GREEN)
        self.results_tree.tag_configure('evenrow', 
                                        background=YOUTUBE_DARK_GRAY, 
                                        foreground=YOUTUBE_TEXT_GREEN)

        for col in COLUMN_ORDER:
            self.results_tree.heading(col, text=col); self.results_tree.column(col, width=150, anchor='w')

        log_frame = ttk.LabelFrame(paned_window, text="Log Output", padding="10")
        paned_window.add(log_frame, weight=1)
        self.log_text = tk.Text(log_frame, state="disabled", wrap="word", height=10, bg=YOUTUBE_LIGHTER_GRAY, fg=YOUTUBE_TEXT_GREEN, relief="flat", borderwidth=0)
        log_scrollbar = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_text.yview)
        self.log_text.config(yscrollcommand=log_scrollbar.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        log_scrollbar.pack(side="right", fill="y")
        
    def browse_input_file(self):
        filename = filedialog.askopenfilename(title="Select Input Excel File", filetypes=(("Excel files", "*.xlsx *.xls"),))
        if filename: self.update_entry(self.input_file_entry, filename)
    def browse_output_file(self):
        filename = filedialog.asksaveasfilename(title="Select Auto-Save Output File", defaultextension=".xlsx", filetypes=(("Excel files", "*.xlsx"),))
        if filename: self.update_entry(self.output_file_entry, filename)
    def update_entry(self, entry, text):
        entry.config(state="normal"); entry.delete(0, tk.END); entry.insert(0, text); entry.config(state="readonly")
    def log(self, message):
        self.log_text.config(state="normal"); self.log_text.insert(tk.END, message + "\n"); self.log_text.see(tk.END); self.log_text.config(state="disabled")
    def process_queues(self):
        try:
            log_message = self.log_queue.get_nowait()
            if log_message is None:
                self.start_button.config(state="normal")
                messagebox.showinfo("Complete", "Processing has finished!")
            else: self.log(str(log_message))
        except queue.Empty: pass
        try:
            result_data = self.results_queue.get_nowait()
            self.displayed_results.append(result_data)
            values = [result_data.get(col, "") for col in COLUMN_ORDER]
            
            # --- MODIFIED: Apply the correct tag when inserting the row ---
            tag = 'evenrow' if len(self.displayed_results) % 2 == 0 else 'oddrow'
            self.results_tree.insert("", tk.END, values=values, tags=(tag,))

            if len(self.displayed_results) == 1: self.download_button.config(state="normal")
        except queue.Empty: pass
        self.master.after(100, self.process_queues)
    def start_processing(self):
        api_key=self.api_key_entry.get().strip(); input_file=self.input_file_entry.get().strip(); output_file=self.output_file_entry.get().strip()
        if not all([api_key, input_file, output_file]):
            messagebox.showerror("Error", "Please fill in all fields."); return
        self.log_text.config(state="normal"); self.log_text.delete(1.0, tk.END); self.log_text.config(state="disabled")
        self.results_tree.delete(*self.results_tree.get_children()); self.displayed_results.clear()
        self.start_button.config(state="disabled"); self.download_button.config(state="disabled")
        self.processing_thread = threading.Thread(target=run_processing, args=(api_key, input_file, output_file, self.log_queue, self.results_queue), daemon=True)
        self.processing_thread.start()
    def download_results(self):
        if not self.displayed_results:
            messagebox.showwarning("No Data", "There are no results to download."); return
        output_filename = filedialog.asksaveasfilename(title="Download Results As", defaultextension=".xlsx", filetypes=(("Excel files", "*.xlsx"),))
        if not output_filename: return
        temp_log_queue = queue.Queue()
        results_df = pd.DataFrame(self.displayed_results)
        if save_dataframe_to_excel(results_df, output_filename, temp_log_queue):
            messagebox.showinfo("Success", f"Successfully downloaded results to:\n{output_filename}")
        else:
            try: error_msg = temp_log_queue.get_nowait()
            except queue.Empty: error_msg = "Failed to save file."
            messagebox.showerror("Error", error_msg)

if __name__ == "__main__":
    root = tk.Tk()
    app = Application(master=root)
    app.mainloop()