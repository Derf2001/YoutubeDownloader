import tkinter as tk
from tkinter import ttk, messagebox
import threading
try:
    import yt_dlp as _yt_dlp
except Exception:
    _yt_dlp = None
import os
import platform
import subprocess
import queue
import sys
import os


class YouTubeDownloader:
    def __init__(self, root):
        self.root = root
        self.root.title("Descargador de Música de YouTube")
        self.root.geometry("700x550")
        self.root.resizable(False, False)

        # Establecer icono de la ventana y taskbar
        try:
            icon_path = self._resource_path("icono.ico")
            # Para Windows, el icono de la esquina usa iconbitmap(.ico)
            if os.path.exists(icon_path):
                try:
                    self.root.iconbitmap(icon_path)
                except Exception:
                    # Fallback a iconphoto (PNG) si fuera necesario
                    pass
        except Exception:
            pass

        self.download_folder = "MusicDownload"
        self.video_download_folder = "VideoDownload"
        os.makedirs(self.download_folder, exist_ok=True)
        os.makedirs(self.video_download_folder, exist_ok=True)

        # Cola de tareas y pool de workers para evitar saturar el UI
        self.task_queue = queue.Queue()
        self.max_workers = 4  # limitar descargas concurrentes (ajustable)
        self.workers = []
        self._start_workers()

        # Aplicar tema oscuro minimalista antes de construir la UI
        self.apply_dark_theme()

        self.build_ui()

    def build_ui(self):
        # Etiqueta y entrada de URL
        ttk.Label(self.root, text="Pega la URL del video o playlist",
                  font=("Arial", 12), style="Dark.TLabel").pack(pady=(16, 6))

        # Fila con Entry y botones a la derecha
        input_row = ttk.Frame(self.root, style="Dark.TFrame")
        input_row.pack(fill='x', padx=20, pady=(0, 6))
        input_row.columnconfigure(0, weight=1)

        # Caja de URL con bordes redondeados
        self.url_entry_container, self.url_entry = self._create_rounded_entry(
            input_row,
            placeholder="https://www.youtube.com/...",
            radius=12,
            bg="#FFFFFF",
            fg=self.colors['input_text']
        )
        self.url_entry_container.grid(row=0, column=0, sticky='ew', padx=(0, 8))

        # Botón con bordes redondeados para iniciar descarga
        self.download_button = self._create_rounded_button(
            input_row,
            text="Iniciar Descarga",
            command=self.start_download,
            radius=12,
            bg="#8A2BE2",
            active_bg="#9C4DFF",
            fg="#FFFFFF",
        )
        self.download_button.grid(row=0, column=1, padx=(0, 8))

        # Botón con bordes redondeados para abrir carpeta
        self.open_folder_button = self._create_rounded_button(
            input_row,
            text="Abrir Carpeta",
            command=self.open_download_folder,
            radius=12,
            bg=self.colors['card'],
            active_bg="#2A2A2A",
            fg=self.colors['accent']
        )
        self.open_folder_button.grid(row=0, column=2)

        # Selector de modo: Audio / Video
        mode_row = ttk.Frame(self.root, style="Dark.TFrame")
        mode_row.pack(fill='x', padx=20, pady=(0, 8))
        ttk.Label(mode_row, text="Modo:", style="Muted.TLabel").pack(side='left')
        self.mode_var = tk.StringVar(value='audio')
        ttk.Radiobutton(mode_row, text="Audio (MP3)", variable=self.mode_var, value='audio').pack(side='left', padx=(8, 4))
        ttk.Radiobutton(mode_row, text="Video (MP4)", variable=self.mode_var, value='video').pack(side='left')

        # Control de concurrencia (aumentar si la red/PC lo permite)
        conc_frame = ttk.Frame(self.root, style="Dark.TFrame")
        conc_frame.pack(pady=2)
        ttk.Label(conc_frame, text="Descargas simultáneas:", font=("Arial", 10), style="Muted.TLabel").pack(side="left", padx=(0, 6))
        self.workers_spin = ttk.Spinbox(conc_frame, from_=1, to=8, width=4, style="Dark.TSpinbox")
        self.workers_spin.set(str(self.max_workers))
        self.workers_spin.pack(side="left")
        ttk.Button(conc_frame, text="Aplicar", command=self.apply_workers_change, style="Dark.TButton").pack(side="left", padx=6)

        # Divider y encabezado de descargas
        ttk.Separator(self.root, orient='horizontal').pack(fill='x', padx=20, pady=(8, 8))
        ttk.Label(self.root, text="DOWNLOADS", font=("Arial", 14, 'bold'), style="Dark.TLabel").pack(anchor='w', padx=20)

        # Contenedor de tareas
        self.canvas = tk.Canvas(self.root, bg=self.colors['bg'], highlightthickness=0)
        self.scroll_y = ttk.Scrollbar(self.root, orient="vertical", command=self.canvas.yview, style="Dark.Vertical.TScrollbar")
        self.frame = ttk.Frame(self.canvas, style="Dark.TFrame")

        self.frame.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.create_window((0, 0), window=self.frame, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scroll_y.set)

        self.canvas.pack(side="left", fill="both", expand=True, padx=(10, 0), pady=10)
        self.scroll_y.pack(side="right", fill="y")

        # Habilitar desplazamiento con la rueda del ratón (multiplataforma)
        self.enable_mousewheel_scroll()

    def enable_mousewheel_scroll(self):
        system = platform.system()

        def _on_mousewheel_windows(event):
            # Windows: delta suele ser múltiplo de 120
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        def _on_mousewheel_mac(event):
            # macOS puede usar delta con valores diferentes
            self.canvas.yview_scroll(int(-1 * (event.delta)), "units")

        def _on_mousewheel_linux_up(event):
            self.canvas.yview_scroll(-1, "units")

        def _on_mousewheel_linux_down(event):
            self.canvas.yview_scroll(1, "units")

        if system == "Windows":
            self.canvas.bind_all("<MouseWheel>", _on_mousewheel_windows)
        elif system == "Darwin":
            self.canvas.bind_all("<MouseWheel>", _on_mousewheel_mac)
        else:
            # Linux: usa Button-4 y Button-5
            self.canvas.bind_all("<Button-4>", _on_mousewheel_linux_up)
            self.canvas.bind_all("<Button-5>", _on_mousewheel_linux_down)

    def _resource_path(self, relative: str) -> str:
        """Resuelve la ruta a recursos tanto en dev como en ejecutable PyInstaller.
        Si está congelado, usa sys._MEIPASS; de lo contrario, la ruta del script.
        """
        try:
            base_path = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))
        except Exception:
            base_path = os.path.dirname(os.path.abspath(__file__))
        return os.path.join(base_path, relative)

    def start_download(self):
        url = self.url_entry.get().strip()
        if not url or getattr(self.url_entry, '_placeholder', False):
            messagebox.showwarning("Advertencia", "Pega una URL válida.")
            return

        self.url_entry.delete(0, tk.END)
        self._set_button_enabled(self.download_button, False)
        threading.Thread(target=self.analyze_url, args=(url,)).start()

    def analyze_url(self, url):
        try:
            if _yt_dlp is None:
                messagebox.showerror("Error", "yt_dlp no está disponible en este ejecutable.\n\nSi estás usando el .exe, vuelve a compilar incluyendo yt_dlp (spec ya lo incluye).")
                return
            ydl_opts = {'quiet': True, 'extract_flat': 'in_playlist'}
            with _yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)

            if 'entries' in info:
                # Es una playlist: preguntar si desea descargarla completa
                total_entries = len(info.get('entries', []))
                should_download_all = messagebox.askyesno(
                    "Playlist detectada",
                    f"Se detectó una playlist con {total_entries} elementos.\n\n¿Deseas descargar la playlist completa?"
                )

                if should_download_all:
                    for entry in info['entries']:
                        # Algunos extract_flat no incluyen 'title'; manejarlo con fallback
                        entry_title = entry.get('title') or entry.get('id') or 'Elemento de playlist'
                        entry_url = entry.get('url') or entry.get('webpage_url')
                        # Si el video está eliminado o no hay URL, saltar la entrada
                        if not entry_url:
                            continue
                        self.download_task(entry_url, entry_title)
                else:
                    # Solo la primera canción
                    entry = info['entries'][0]
                    entry_title = entry.get('title') or entry.get('id') or 'Elemento de playlist'
                    entry_url = entry.get('url') or entry.get('webpage_url')
                    if entry_url:
                        self.download_task(entry_url, entry_title)
            else:
                self.download_task(info['webpage_url'], info['title'])

        except Exception as e:
            messagebox.showerror("Error", f"Ocurrió un error: {e}")
        finally:
            self._set_button_enabled(self.download_button, True)

    def download_task(self, url, title):
        # Tarjeta con bordes redondeados
        task_frame = self._create_rounded_frame(self.frame, radius=12, bg=self.colors['card'])
        task_frame.pack(fill='x', padx=20, pady=8)

        row = ttk.Frame(task_frame.inner, style="Card.TFrame")
        row.pack(fill='x', padx=12, pady=10)

        # Miniatura placeholder
        thumb_img = self._create_placeholder_image(48, 48, self.colors['card'], '#2A2A2A')
        thumb_label = ttk.Label(row, image=thumb_img, style="Card.TFrame")
        thumb_label.image = thumb_img
        thumb_label.pack(side='left', padx=(0, 12))

        content = ttk.Frame(row, style="Card.TFrame")
        content.pack(side='left', fill='x', expand=True)

        title_label = ttk.Label(content, text=title, font=("Arial", 11), style="Dark.TLabel")
        title_label.pack(anchor='w')

        progress = ttk.Progressbar(content, length=150, mode='determinate', style="Dark.Horizontal.TProgressbar")
        progress.pack(fill='x', pady=(6, 2))

        status_label = ttk.Label(content, text="0% • 0.0 MB/s", font=("Arial", 9), style="Muted.TLabel")
        status_label.pack(anchor='w')

        # Desplazar hacia abajo para mostrar la nueva descarga
        self.root.after(10, self.scroll_to_bottom)

        # Encolar tarea para que la procese un worker
        self.task_queue.put({
            'url': url,
            'progressbar': progress,
            'parent_frame': task_frame.inner,
            'title': title,
            'status_label': status_label,
        })

    def _start_workers(self):
        for _ in range(self.max_workers):
            t = threading.Thread(target=self._worker_loop, daemon=True)
            t.start()
            self.workers.append(t)

    def apply_workers_change(self):
        try:
            new_max = int(self.workers_spin.get())
        except Exception:
            messagebox.showwarning("Advertencia", "Valor inválido para descargas simultáneas.")
            return
        if new_max <= 0:
            messagebox.showwarning("Advertencia", "Debe ser al menos 1.")
            return
        # Si se incrementa, añadir más workers; si se reduce, se aplica para futuros incrementos
        if new_max > self.max_workers:
            add = new_max - self.max_workers
            self.max_workers = new_max
            for _ in range(add):
                t = threading.Thread(target=self._worker_loop, daemon=True)
                t.start()
                self.workers.append(t)
        else:
            # No matamos hilos existentes; actualizamos el máximo para futuras sesiones
            self.max_workers = new_max
            messagebox.showinfo("Concurrencia actualizada", "Se aplicará la reducción cuando reinicie la app.")

    def _worker_loop(self):
        while True:
            task = self.task_queue.get()
            try:
                if self.mode_var.get() == 'video':
                    self.download_video(task['url'], task['progressbar'], task['parent_frame'], task.get('status_label'))
                else:
                    self.download_audio(task['url'], task['progressbar'], task['parent_frame'], task.get('status_label'))
            finally:
                self.task_queue.task_done()

    def scroll_to_bottom(self):
        try:
            # Asegurar que el canvas tenga la región actualizada
            self.root.update_idletasks()
            # Usa desplazamiento suave
            self.smooth_scroll_to_bottom()
        except Exception:
            pass

    def smooth_scroll_to_bottom(self, steps: int = 10, delay_ms: int = 15):
        try:
            # Posición actual y destino (final)
            current = self.canvas.yview()[0]
            target = 1.0
            if current >= target:
                return
            delta = (target - current) / max(1, steps)

            def _step(i=0, pos=current):
                new_pos = min(1.0, pos + delta)
                self.canvas.yview_moveto(new_pos)
                if i < steps and new_pos < 1.0:
                    self.root.after(delay_ms, _step, i + 1, new_pos)

            _step()
        except Exception:
            # Fallback a movimiento instantáneo
            self.canvas.yview_moveto(1.0)

    def download_audio(self, url, progressbar, parent_frame, status_label=None):
        last_update_percent = {'value': 0}

        def hook(d):
            if d['status'] == 'downloading':
                total = d.get('total_bytes') or d.get('total_bytes_estimate')
                downloaded = d.get('downloaded_bytes', 0)
                speed = d.get('speed')
                if total:
                    percent = downloaded / total * 100
                    # Reducir frecuencia de actualización para no saturar el UI
                    if percent - last_update_percent['value'] >= 2 or percent >= 99:
                        last_update_percent['value'] = percent
                        self.root.after(0, lambda p=percent: progressbar.configure(value=p))
                        if status_label is not None:
                            self.root.after(0, lambda p=percent, s=speed: status_label.configure(text=f"{int(p)}% • {self._format_speed(s)}"))
            elif d['status'] == 'finished':
                self.root.after(0, lambda: progressbar.pack_forget())
                def add_completed():
                    if status_label is not None:
                        # Marcar en verde usando el estilo Success.TLabel
                        try:
                            status_label.configure(style="Success.TLabel", text="Completado • ")
                        except Exception:
                            status_label.configure(text="Completado • ")
                        open_btn = ttk.Button(parent_frame, text="Abrir", style="Link.TButton", command=self.open_download_folder)
                        open_btn.pack(side='right', padx=10)
                    else:
                        completed_label = ttk.Label(parent_frame, text="Completado",
                                                    style="Success.TLabel")
                        completed_label.pack(side='right', padx=5)
                self.root.after(0, add_completed)
            elif d.get('status') == 'error':
                # Cancelar esta descarga única al error
                self.root.after(0, lambda: progressbar.pack_forget())
                def add_cancelled():
                    # Mostrar estado en rojo
                    try:
                        if status_label is not None:
                            status_label.configure(style="Error.TLabel", text="Cancelado")
                        else:
                            cancelled_label = ttk.Label(parent_frame, text="Cancelado", style="Error.TLabel")
                            cancelled_label.pack(side='right', padx=5)
                    except Exception:
                        cancelled_label = ttk.Label(parent_frame, text="Cancelado", style="Error.TLabel")
                        cancelled_label.pack(side='right', padx=5)
                self.root.after(0, add_cancelled)
                self.root.after(10, self.scroll_to_bottom)

        if _yt_dlp is None:
            self.root.after(0, lambda: progressbar.pack_forget())
            def add_cancelled():
                cancelled_label = ttk.Label(parent_frame, text="yt_dlp no disponible", style="Error.TLabel")
                cancelled_label.pack(side='right', padx=5)
            self.root.after(0, add_cancelled)
            self.root.after(10, self.scroll_to_bottom)
            return

        ydl_opts = {
            'format': 'bestaudio/best',
            'outtmpl': os.path.join(self.download_folder, '%(title)s.%(ext)s'),
            'quiet': True,
            'progress_hooks': [hook],
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            }],
        }

        try:
            with _yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
        except Exception as e:
            # Cancelar esta descarga única y reflejar en UI
            self.root.after(0, lambda: progressbar.pack_forget())
            def add_cancelled():
                cancelled_label = ttk.Label(parent_frame, text="Cancelado",
                                            style="Error.TLabel")
                cancelled_label.pack(side='right', padx=5)
            self.root.after(0, add_cancelled)
            self.root.after(10, self.scroll_to_bottom)

    def _apply_placeholder(self, entry: ttk.Entry, text: str):
        # Placeholder en entries
        def on_focus_in(_):
            if getattr(entry, '_placeholder', False):
                entry.delete(0, 'end')
                entry.configure(foreground=self.colors.get('input_text', self.colors['text']))
                entry._placeholder = False
        def on_focus_out(_):
            if entry.get() == '':
                entry.insert(0, text)
                entry.configure(foreground=self.colors['muted'])
                entry._placeholder = True
        entry._placeholder = False
        on_focus_out(None)
        entry.bind('<FocusIn>', on_focus_in)
        entry.bind('<FocusOut>', on_focus_out)

    def _create_placeholder_image(self, w: int, h: int, bg: str, inner: str):
        img = tk.PhotoImage(width=w, height=h)
        img.put(bg, to=(0, 0, w, h))
        img.put(inner, to=(4, 4, w-4, h-4))
        return img

    def _create_rounded_button(self, parent, text: str, command, radius: int = 10,
                                bg: str = "#8A2BE2", active_bg: str = "#9C4DFF", fg: str = "#FFFFFF"):
        # Crea un botón con esquinas redondeadas usando Canvas para simular border-radius.
        # Devuelve un widget que se puede ubicar con grid/pack/place.
        frame = ttk.Frame(parent, style="Dark.TFrame")

        # Canvas para dibujar el botón
        canvas = tk.Canvas(frame, width=150, height=36, bg=self.colors['bg'], highlightthickness=0)
        canvas.grid(row=0, column=0, sticky='nsew')

        # Función para dibujar un rectángulo redondeado
        def draw_rounded_rect(x1, y1, x2, y2, r, fill):
            canvas.create_arc(x1, y1, x1 + 2*r, y1 + 2*r, start=90, extent=90, fill=fill, outline=fill)
            canvas.create_arc(x2 - 2*r, y1, x2, y1 + 2*r, start=0, extent=90, fill=fill, outline=fill)
            canvas.create_arc(x1, y2 - 2*r, x1 + 2*r, y2, start=180, extent=90, fill=fill, outline=fill)
            canvas.create_arc(x2 - 2*r, y2 - 2*r, x2, y2, start=270, extent=90, fill=fill, outline=fill)
            canvas.create_rectangle(x1 + r, y1, x2 - r, y2, fill=fill, outline=fill)
            canvas.create_rectangle(x1, y1 + r, x2, y2 - r, fill=fill, outline=fill)

        # Dibujar el botón inicial
        draw_rounded_rect(2, 2, 148, 34, radius, bg)
        text_id = canvas.create_text(75, 18, text=text, fill=fg, font=("Arial", 11, "bold"))

        # Manejo de hover/press
        def on_enter(_):
            canvas.delete("all")
            draw_rounded_rect(2, 2, 148, 34, radius, active_bg)
            canvas.create_text(75, 18, text=text, fill=fg, font=("Arial", 11, "bold"))

        def on_leave(_):
            canvas.delete("all")
            draw_rounded_rect(2, 2, 148, 34, radius, bg)
            canvas.create_text(75, 18, text=text, fill=fg, font=("Arial", 11, "bold"))

        def on_click(_):
            try:
                command()
            except Exception:
                pass

        canvas.bind("<Enter>", on_enter)
        canvas.bind("<Leave>", on_leave)
        canvas.bind("<Button-1>", on_click)

        # Permitir que el contenedor se use como si fuera un botón normal
        frame.grid = lambda *args, **kwargs: ttk.Frame.grid(frame, *args, **kwargs)
        frame.pack = lambda *args, **kwargs: ttk.Frame.pack(frame, *args, **kwargs)
        frame.place = lambda *args, **kwargs: ttk.Frame.place(frame, *args, **kwargs)

        # Interceptar configure/config para soportar state="disabled"/"normal"
        def _config(**kwargs):
            state = kwargs.pop("state", None)
            if state is not None:
                set_state(state)
            if kwargs:
                ttk.Frame.config(frame, **kwargs)
        frame.config = _config
        frame.configure = _config

        # Exponer métodos comunes para habilitar/deshabilitar
        def set_state(state):
            # visualmente atenuar si se deshabilita
            if state == "disabled":
                canvas.itemconfigure(text_id, fill="#DDDDDD")
                canvas.unbind("<Button-1>")
            else:
                canvas.itemconfigure(text_id, fill=fg)
                canvas.bind("<Button-1>", on_click)
        frame.state = set_state

        return frame

    def _set_button_enabled(self, btn, enabled: bool):
        try:
            # Nuestro botón redondeado soporta config(state=...)
            btn.config(state="normal" if enabled else "disabled")
        except Exception:
            # Fallback para ttk.Button
            try:
                btn.configure(state="normal" if enabled else "disabled")
            except Exception:
                pass

    def _create_rounded_entry(self, parent, placeholder: str = "", radius: int = 10,
                               bg: str = "#FFFFFF", fg: str = "#000000"):
        container = ttk.Frame(parent, style="Dark.TFrame")
        canvas = tk.Canvas(container, height=36, bg=self.colors['bg'], highlightthickness=0)
        canvas.pack(fill='both', expand=True)

        def draw(width, height):
            canvas.delete("all")
            r = radius
            x1, y1, x2, y2 = 2, 2, width-2, height-2
            def rr(x1, y1, x2, y2, r, fill):
                canvas.create_arc(x1, y1, x1 + 2*r, y1 + 2*r, start=90, extent=90, fill=fill, outline=fill)
                canvas.create_arc(x2 - 2*r, y1, x2, y1 + 2*r, start=0, extent=90, fill=fill, outline=fill)
                canvas.create_arc(x1, y2 - 2*r, x1 + 2*r, y2, start=180, extent=90, fill=fill, outline=fill)
                canvas.create_arc(x2 - 2*r, y2 - 2*r, x2, y2, start=270, extent=90, fill=fill, outline=fill)
                canvas.create_rectangle(x1 + r, y1, x2 - r, y2, fill=fill, outline=fill)
                canvas.create_rectangle(x1, y1 + r, x2, y2 - r, fill=fill, outline=fill)
            rr(x1, y1, x2, y2, r, bg)

        def on_configure(event):
            draw(event.width, event.height)
            entry.place(x=12, y=6, width=event.width - 24, height=event.height - 12)

        canvas.bind('<Configure>', on_configure)

        entry = tk.Entry(container, borderwidth=0, relief='flat', bg=bg, fg=fg,
                         insertbackground=fg, font=("Arial", 12))

        self._apply_placeholder(entry, placeholder)

        return container, entry

    def _create_rounded_frame(self, parent, radius: int = 10, bg: str = "#1E1E1E"):
        # Contenedor que dibuja un rectángulo redondeado como fondo
        outer = ttk.Frame(parent, style="Dark.TFrame")
        # Aumentar altura base de la tarjeta
        canvas = tk.Canvas(outer, height=96, bg=self.colors['bg'], highlightthickness=0)
        canvas.pack(fill='both', expand=True)

        inner = ttk.Frame(outer, style="Card.TFrame")

        def draw(width, height):
            canvas.delete("all")
            r = radius
            x1, y1, x2, y2 = 2, 2, width-2, height-2
            def rr(x1, y1, x2, y2, r, fill):
                canvas.create_arc(x1, y1, x1 + 2*r, y1 + 2*r, start=90, extent=90, fill=fill, outline=fill)
                canvas.create_arc(x2 - 2*r, y1, x2, y1 + 2*r, start=0, extent=90, fill=fill, outline=fill)
                canvas.create_arc(x1, y2 - 2*r, x1 + 2*r, y2, start=180, extent=90, fill=fill, outline=fill)
                canvas.create_arc(x2 - 2*r, y2 - 2*r, x2, y2, start=270, extent=90, fill=fill, outline=fill)
                canvas.create_rectangle(x1 + r, y1, x2 - r, y2, fill=fill, outline=fill)
                canvas.create_rectangle(x1, y1 + r, x2, y2 - r, fill=fill, outline=fill)
            rr(x1, y1, x2, y2, r, bg)
            # Ajustar para que se extienda un poco más a la izquierda y sea más alta
            inner.place(x=8, y=6, width=width - 16, height=height - 12)

        def on_configure(event):
            draw(event.width, event.height)

        canvas.bind('<Configure>', on_configure)

        # Exponer métodos de layout del contenedor externo
        outer.grid = lambda *args, **kwargs: ttk.Frame.grid(outer, *args, **kwargs)
        outer.pack = lambda *args, **kwargs: ttk.Frame.pack(outer, *args, **kwargs)
        outer.place = lambda *args, **kwargs: ttk.Frame.place(outer, *args, **kwargs)

        # Para que el llamador pueda añadir contenido dentro del frame
        outer.inner = inner

        return outer

    def _format_speed(self, speed):
        if not speed or speed <= 0:
            return "0.0 MB/s"
        units = ['B/s', 'KB/s', 'MB/s', 'GB/s']
        i = 0
        while speed >= 1024 and i < len(units) - 1:
            speed /= 1024.0
            i += 1
        return f"{speed:.1f} {units[i]}"

    def apply_dark_theme(self):
        # Paleta minimalista oscura
        self.colors = {
            'bg': '#121212',
            'card': '#1E1E1E',
            'muted': '#A0A0A0',
            'text': '#E0E0E0',
            'accent': '#3EA6FF',
            'success': '#22C55E',
            'error': '#EF4444',
            'input_text': '#0A0A0A'  # texto para campos sobre fondo claro
        }
        try:
            style = ttk.Style()
            style.theme_use('clam')

            # Ventana raíz
            self.root.configure(bg=self.colors['bg'])

            # Frames
            style.configure('Dark.TFrame', background=self.colors['bg'])
            style.configure('Card.TFrame', background=self.colors['card'])

            # Labels
            style.configure('Dark.TLabel', background=self.colors['bg'], foreground=self.colors['text'])
            style.configure('Muted.TLabel', background=self.colors['bg'], foreground=self.colors['muted'])
            style.configure('Success.TLabel', background=self.colors['bg'], foreground=self.colors['success'], font=('Arial', 11, 'bold'))
            style.configure('Error.TLabel', background=self.colors['bg'], foreground=self.colors['error'], font=('Arial', 11, 'bold'))

            # Entry / Spinbox
            # Entry blanco con texto oscuro
            style.configure('Dark.TEntry', fieldbackground='#FFFFFF', foreground=self.colors['input_text'], background='#FFFFFF', padding=(12, 10))
            style.configure('Dark.TSpinbox', fieldbackground=self.colors['card'], foreground=self.colors['text'], background=self.colors['card'])

            # Buttons
            style.configure('Dark.TButton', background=self.colors['card'], foreground=self.colors['text'], padding=6)
            style.map('Dark.TButton', background=[('active', '#2A2A2A')])
            # Botón acento tipo "Start Download"
            style.configure('Accent.TButton', background='#8A2BE2', foreground='#FFFFFF', padding=8)
            style.map('Accent.TButton', background=[('active', '#9C4DFF')])
            # Botón con contorno estilo "Open Folder"
            style.configure('Outline.TButton', background=self.colors['bg'], foreground=self.colors['text'], padding=8, relief='groove')
            # Botón tipo enlace
            style.configure('Link.TButton', background=self.colors['card'], foreground=self.colors['accent'], padding=0)

            # Progressbar
            style.configure('Dark.Horizontal.TProgressbar', troughcolor=self.colors['card'], background=self.colors['accent'])

            # Scrollbar vertical oscuro
            style.configure('Dark.Vertical.TScrollbar',
                            troughcolor=self.colors['bg'],
                            background=self.colors['card'],
                            arrowcolor=self.colors['text'],
                            bordercolor=self.colors['bg'],
                            darkcolor=self.colors['card'],
                            lightcolor=self.colors['card'])
            style.map('Dark.Vertical.TScrollbar',
                      background=[('active', '#2A2A2A')])
        except Exception:
            # Si falla la personalización, continuar sin bloquear
            pass

    def open_download_folder(self):
        # Abrir carpeta según modo activo
        path = os.path.abspath(self.video_download_folder if getattr(self, 'mode_var', None) and self.mode_var.get() == 'video' else self.download_folder)
        system = platform.system()

        try:
            if system == "Windows":
                os.startfile(path)
            elif system == "Darwin":  # macOS
                subprocess.call(["open", path])
            else:  # Linux
                subprocess.call(["xdg-open", path])
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo abrir la carpeta: {e}")

    def download_video(self, url, progressbar, parent_frame, status_label=None):
        last_update_percent = {'value': 0}

        def hook(d):
            if d['status'] == 'downloading':
                total = d.get('total_bytes') or d.get('total_bytes_estimate')
                downloaded = d.get('downloaded_bytes', 0)
                speed = d.get('speed')
                if total:
                    percent = downloaded / total * 100
                    if percent - last_update_percent['value'] >= 2 or percent >= 99:
                        last_update_percent['value'] = percent
                        self.root.after(0, lambda p=percent: progressbar.configure(value=p))
                        if status_label is not None:
                            self.root.after(0, lambda p=percent, s=speed: status_label.configure(text=f"{int(p)}% • {self._format_speed(s)}"))
            elif d['status'] == 'finished':
                self.root.after(0, lambda: progressbar.pack_forget())
                def add_completed():
                    if status_label is not None:
                        try:
                            status_label.configure(style="Success.TLabel", text="Completado • ")
                        except Exception:
                            status_label.configure(text="Completado • ")
                        open_btn = ttk.Button(parent_frame, text="Abrir", style="Link.TButton", command=self.open_download_folder)
                        open_btn.pack(side='right', padx=10)
                    else:
                        completed_label = ttk.Label(parent_frame, text="Completado", style="Success.TLabel")
                        completed_label.pack(side='right', padx=5)
                self.root.after(0, add_completed)
            elif d.get('status') == 'error':
                self.root.after(0, lambda: progressbar.pack_forget())
                def add_cancelled():
                    try:
                        if status_label is not None:
                            status_label.configure(style="Error.TLabel", text="Cancelado")
                        else:
                            cancelled_label = ttk.Label(parent_frame, text="Cancelado", style="Error.TLabel")
                            cancelled_label.pack(side='right', padx=5)
                    except Exception:
                        cancelled_label = ttk.Label(parent_frame, text="Cancelado", style="Error.TLabel")
                        cancelled_label.pack(side='right', padx=5)
                self.root.after(0, add_cancelled)
                self.root.after(10, self.scroll_to_bottom)

        if _yt_dlp is None:
            self.root.after(0, lambda: progressbar.pack_forget())
            def add_cancelled():
                cancelled_label = ttk.Label(parent_frame, text="yt_dlp no disponible", style="Error.TLabel")
                cancelled_label.pack(side='right', padx=5)
            self.root.after(0, add_cancelled)
            self.root.after(10, self.scroll_to_bottom)
            return

        ydl_opts = {
            'format': 'bestvideo*+bestaudio/best',
            'outtmpl': os.path.join(self.video_download_folder, '%(title)s.%(ext)s'),
            'quiet': True,
            'progress_hooks': [hook],
            'merge_output_format': 'mp4',
            'postprocessors': [{
                'key': 'FFmpegVideoConvertor',
                'preferedformat': 'mp4'
            }],
        }

        try:
            with _yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
        except Exception:
            self.root.after(0, lambda: progressbar.pack_forget())
            def add_cancelled():
                cancelled_label = ttk.Label(parent_frame, text="Cancelado", style="Error.TLabel")
                cancelled_label.pack(side='right', padx=5)
            self.root.after(0, add_cancelled)
            self.root.after(10, self.scroll_to_bottom)


if __name__ == "__main__":
    root = tk.Tk()
    app = YouTubeDownloader(root)
    root.mainloop()
