import os, sys, time, subprocess, random, select, termios, tty, json

# --- SETUP & DEPENDENCIES ---
try:
    import yt_dlp
except ImportError:
    print("\033[31mError: You need to install the engine first. Run: pip install yt-dlp\033[0m")
    sys.exit(1)

# Style Colors (ANSI)
CYAN, MAGENTA, YELLOW, WHITE, GRAY, RESET = "\033[36m", "\033[35m", "\033[33m", "\033[37m", "\033[90m", "\033[0m"
BOLD, HIDE, SHOW, HOME, CLEAR, CL_LINE = "\033[1m", "\033[?25l", "\033[?25h", "\033[H", "\033[2J", "\033[K"

BANNER = fr"""{MAGENTA}{BOLD}
  _  __  _____   _   _  _____  _      
 | |/ / |  __ \ | | | ||  ___|| |     
 | ' /  | |__) || | | || |__  | |     
 |  <   |  _  / | | | ||  __| | |     
 | . \  | | \ \ | |_| || |___ | |____ 
 |_|\_\ |_|  \_\ \___/ |_____||______|
{RESET}"""

# --- HELPER FUNCTIONS ---

def restore_terminal():
    """Brings the cursor and colors back to normal on exit."""
    os.system("stty sane")
    sys.stdout.write(SHOW + RESET + "\n")

def create_rainbow_viz():
    """Generates a random colored dancing bar visualizer."""
    colors = ["\033[31m", "\033[33m", "\033[32m", "\033[36m", "\033[34m", "\033[35m"]
    bars = [' ', '▂', '▃', '▄', '▅', '▆', '▇', '█']
    return "".join(random.choice(colors) + random.choice(bars) for _ in range(35)) + RESET

def update_mpv(socket, command_data):
    """Sends instructions (volume/seek) to the music player silently."""
    try:
        json_cmd = json.dumps(command_data).encode()
        subprocess.run(['socat', '-', socket], input=json_cmd + b'\n', 
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except: pass

def draw_hud(title, current_sec, total_sec, volume, show_vol_bar):
    """Refreshes the screen with the player interface."""
    sys.stdout.write(HOME) # Jump to top
    sys.stdout.write(f"{BANNER}{CL_LINE}\n")
    sys.stdout.write(f"{CYAN}{BOLD} NOW PLAYING: {WHITE}{title[:45]}{RESET}{CL_LINE}\n")
    sys.stdout.write(f"{GRAY} ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━{RESET}{CL_LINE}\n")
    sys.stdout.write(f" {create_rainbow_viz()}{CL_LINE}\n\n")

    # Time Progress Bar
    bar_width = 25
    progress = current_sec / total_sec if total_sec > 0 else 0
    filled = int(bar_width * progress)
    slider = f"{MAGENTA}━" * filled + f"{WHITE}╸{GRAY}" + f"━" * (bar_width - filled)
    
    cur_m, cur_s = divmod(int(current_sec), 60)
    tot_m, tot_s = divmod(int(total_sec), 60)
    sys.stdout.write(f" {WHITE}TIME: {slider} {cur_m}:{cur_s:02d}/{tot_m}:{tot_s:02d}{RESET}{CL_LINE}\n")

    # Volume HUD
    if show_vol_bar:
        v_fill = int(15 * (volume / 100))
        v_bar = f"{WHITE}━" * v_fill + f"{MAGENTA}╋{GRAY}" + f"━" * (15 - v_fill - 1)
        sys.stdout.write(f"\n 🔊 {v_bar} {volume}%{CL_LINE}\n")
    else:
        sys.stdout.write(f"\n{CL_LINE}\n")

    sys.stdout.write(f"\n {GRAY}[←/→] Seek  [↑/↓] Vol  [q] Stop{RESET}{CL_LINE}\n")
    sys.stdout.flush()

# --- MAIN LOGIC ---

def play_audio(track_data):
    """Handles the streaming session."""
    os.system("clear")
    print(f"{YELLOW}📡 Fetching high-quality stream...{RESET}")
    
    with yt_dlp.YoutubeDL({'format': 'bestaudio', 'quiet': True}) as ydl:
        info = ydl.extract_info(track_data['url'], download=False)
    
    # Setup MPV player with a private communication socket
    socket = f"/data/data/com.termux/files/usr/tmp/mpv_{random.randint(1000,9999)}"
    player_proc = subprocess.Popen(["mpv", "--no-video", "--no-terminal", 
                                    f"--input-ipc-server={socket}", info['url']], 
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    
    volume, vol_timer = 100, 0
    fd = sys.stdin.fileno()
    old_term_settings = termios.tcgetattr(fd)
    
    try:
        tty.setcbreak(fd) # Enable instant key-press detection
        sys.stdout.write(HIDE + CLEAR)
        start_time = time.time()
        
        while player_proc.poll() is None:
            now = time.time()
            draw_hud(info.get('title',''), now - start_time, info.get('duration',1), volume, now < vol_timer)
            
            # Listen for keys
            if select.select([sys.stdin], [], [], 0)[0]:
                key = sys.stdin.read(1)
                if key == '\x1b': # Arrow key sequences
                    sys.stdin.read(1); arrow = sys.stdin.read(1)
                    if arrow == 'A': # UP
                        volume = min(volume + 5, 100); vol_timer = now + 2
                        update_mpv(socket, {"command": ["set_property", "volume", volume]})
                    elif arrow == 'B': # DOWN
                        volume = max(volume - 5, 0); vol_timer = now + 2
                        update_mpv(socket, {"command": ["set_property", "volume", volume]})
                    elif arrow == 'C': # RIGHT (Seek Forward)
                        update_mpv(socket, {"command": ["seek", 10, "relative"]})
                        start_time -= 10
                    elif arrow == 'D': # LEFT (Seek Back)
                        update_mpv(socket, {"command": ["seek", -10, "relative"]})
                        start_time += 10
                elif key.lower() == 'q':
                    break
            time.sleep(0.1)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old_term_settings)
        player_proc.terminate()
        if os.path.exists(socket): os.remove(socket)
        restore_terminal()

def download_track():
    """Search and download as MP3."""
    os.system("clear")
    query = input(f"{CYAN}{BOLD}🔍 Search MP3 to Download: {RESET}")
    print(f"{YELLOW}Searching YouTube...{RESET}")
    with yt_dlp.YoutubeDL({'quiet': True, 'extract_flat': True}) as ydl:
        results = ydl.extract_info(f"ytsearch10:{query}", download=False)['entries']
    
    os.system("clear")
    print(f"{MAGENTA}DOWNLOAD RESULTS:{RESET}")
    for i, t in enumerate(results): print(f" [{i+1}] {t['title'][:60]}")
    
    try:
        choice = int(input(f"\n{BOLD}Select Number: {RESET}"))
        url = results[choice-1]['url']
        save_path = "/sdcard/Download/%(title)s.%(ext)s"
        print(f"{YELLOW}📥 Downloading to /sdcard/Download/...{RESET}")
        
        opts = {
            'format': 'bestaudio/best',
            'postprocessors': [{'key': 'FFmpegExtractAudio','preferredcodec': 'mp3','preferredquality': '320'}],
            'outtmpl': save_path,
        }
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
        print(f"{GREEN}✅ Download Complete!{RESET}")
        time.sleep(2)
    except: print("Invalid Selection."); time.sleep(1)

def main():
    while True:
        os.system("clear")
        print(BANNER)
        print(f" [1] 🎵 Search & Play Stream\n [2] 📥 Search & Download MP3\n [3] ❌ Exit")
        cmd = input(f"\n{MAGENTA}KRUEL> {RESET}")
        
        if cmd == '1':
            query = input("Enter Song Name: ")
            with yt_dlp.YoutubeDL({'format': 'bestaudio','quiet':True,'extract_flat':True}) as ydl:
                results = ydl.extract_info(f"ytsearch10:{query}", download=False)['entries']
            os.system("clear")
            print(BANNER)
            for i,t in enumerate(results): print(f" [{i+1}] {t['title'][:60]}")
            try:
                sel = int(input(f"\n{BOLD}Pick a song: {RESET}"))
                play_audio(results[sel-1])
            except: pass
        elif cmd == '2': download_track()
        elif cmd == '3': break

if __name__ == "__main__":
    main()
EOF
