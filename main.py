import os
import sys
import time
import requests
import threading
from concurrent.futures import ThreadPoolExecutor
from pystyle import Colors, Colorate

class Stats:
    def __init__(self):
        self.sent = 0
        self.rate_limited = 0
        self.failed = 0
        self.lock = threading.Lock()

    def add_sent(self):
        with self.lock:
            self.sent += 1

    def add_rate_limited(self):
        with self.lock:
            self.rate_limited += 1

    def add_failed(self):
        with self.lock:
            self.failed += 1

rate_limit_lock = threading.Lock()
rate_limit_until = 0.0

def clear_screen():
    os.system('cls' if os.name == 'nt' else 'clear')

def set_title(title_text="ryuga Webhook Suite"):
    if os.name == 'nt':
        os.system(f'title {title_text}')

def print_banner():
    banner = r"""
                                                                      
                                     ____        _     __             _    _____               
                                    / __ \____ _(_)___/ /__  _____   | |  / /__ \            
                                   / /_/ / __ `/ / __  / _ \/ ___/   | | / /__/ /             
                                  / _, _/ /_/ / / /_/ /  __/ /       | |/ // __/               
                                 /_/ |_|\__,_/_/\__,_/\___/_/        |___//____/            
                          ┌────────────────────────────┬───────────────────────────────────┐   
                          │   (¯`·.¸¸.·´¯`·.¸¸.·´¯)    │ ┌───────────────────────────────┐ │   
                          │   ( \                 / )  │ │ https://youtube.com/@ryuga   │ │   
                          │  ( \ )               ( / ) │ │                               │ │   
                          │ ( ) ( Made - by ryuga ) ( )│ │ https://github.com/ryuga      │ │   
                          │  ( / )               ( \ ) │ │                               │ │   
                          │   ( /                 \ )  │ │ https://discord.gg/32UtHy3jyS │ │   
                          │    (_.·´¯`·.¸¸.·´¯`·.¸_)   │ └───────────────────────────────┘ │   
                          └────────────────────────────┴───────────────────────────────────┘   
    """
    print(Colorate.Horizontal(Colors.green_to_blue, banner))

def print_menu():
    menu = """
    ┌─────────────────────────────────────────────────────────────┐
    │  [1] 🚀 Fast Text Spammer                                   │
    │  [2] 🔗 URL / Image / GIF Spammer                           │
    │  [3] 🔍 Webhook Info Lookup                                 │
    │  [4] 🎨 Custom Embed Spammer                                │
    │  [5] 💣 Delete Webhook                                      │
    │  [6] 🚪 Exit                                                │
    └─────────────────────────────────────────────────────────────┘
    """
    print(Colorate.Horizontal(Colors.cyan_to_blue, menu))

def get_input(prompt_text):
    try:
        return input(Colorate.Horizontal(Colors.blue_to_cyan, prompt_text))
    except (KeyboardInterrupt, EOFError):
        print("\nExiting...")
        sys.exit(0)

def get_int_input(prompt_text, default=0):
    while True:
        user_in = get_input(prompt_text).strip()
        if not user_in:
            return default
        try:
            val = int(user_in)
            if val < 0:
                print(Colorate.Horizontal(Colors.red_to_yellow, "[-] Please enter a positive number."))
                continue
            return val
        except ValueError:
            print(Colorate.Horizontal(Colors.red_to_yellow, "[-] Invalid number, please try again."))

def get_float_input(prompt_text, default=0.0):
    while True:
        user_in = get_input(prompt_text).strip()
        if not user_in:
            return default
        try:
            val = float(user_in)
            if val < 0:
                print(Colorate.Horizontal(Colors.red_to_yellow, "[-] Please enter a positive number."))
                continue
            return val
        except ValueError:
            print(Colorate.Horizontal(Colors.red_to_yellow, "[-] Invalid number, please try again."))

def extract_retry_after(response):
    try:
        res_json = response.json()
        if isinstance(res_json, dict) and "retry_after" in res_json:
            return float(res_json["retry_after"])
    except Exception:
        pass
    
    header_val = response.headers.get("Retry-After") or response.headers.get("X-RateLimit-Reset-After")
    if header_val:
        try:
            val = float(header_val)
            if val > 1000:
                val /= 1000.0
            return val
        except ValueError:
            pass
    return 1.0

def safe_request(session, method, url, index=None, **kwargs):
    global rate_limit_until
    was_rate_limited = False
    
    while True:
        now = time.time()
        with rate_limit_lock:
            wait_time = rate_limit_until - now
        if wait_time > 0:
            time.sleep(wait_time)

        response = session.request(method, url, **kwargs)
        if response.status_code == 429:
            was_rate_limited = True
            retry_after = extract_retry_after(response)
            
            with rate_limit_lock:
                rate_limit_until = max(rate_limit_until, time.time() + retry_after)
                
            prefix = f"[-] [{index + 1}] " if index is not None else "[-] "
            print(Colorate.Horizontal(Colors.red_to_yellow, f"{prefix}Rate limited (HTTP 429). Waiting {retry_after:.2f}s cooldown..."))
            time.sleep(retry_after)
            continue
        
        return response, was_rate_limited

def send_payload(session, webhook_url, payload, index, stats):
    try:
        response, was_rate_limited = safe_request(session, "POST", webhook_url, index=index, json=payload, timeout=10)
        if was_rate_limited:
            stats.add_rate_limited()
            
        if response.status_code in (200, 204):
            stats.add_sent()
            print(Colorate.Horizontal(Colors.green_to_cyan, f"[+] [{index + 1}] Message sent! | Total Sent: {stats.sent}"))
        else:
            stats.add_failed()
            print(Colorate.Horizontal(Colors.red_to_purple, f"[-] [{index + 1}] Failed with HTTP {response.status_code}"))
    except requests.RequestException as e:
        stats.add_failed()
        print(Colorate.Horizontal(Colors.red_to_purple, f"[-] [{index + 1}] Network error: {e}"))

def run_spammer(webhook_url, base_payload, count, delay_ms, max_workers=50):
    global rate_limit_until
    rate_limit_until = 0.0

    session = requests.Session()
    adapter = requests.adapters.HTTPAdapter(pool_connections=max_workers, pool_maxsize=max_workers)
    session.mount("https://", adapter)
    session.mount("http://", adapter)

    delay_sec = delay_ms / 1000.0
    stats = Stats()

    print(Colorate.Horizontal(Colors.blue_to_cyan, f"\n[!] Spammer initiated: {count} messages, {delay_ms}ms delay\n"))
    workers = min(max_workers, max(count, 1))

    with ThreadPoolExecutor(max_workers=workers) as executor:
        for i in range(count):
            executor.submit(send_payload, session, webhook_url, base_payload, i, stats)
            if delay_sec > 0:
                time.sleep(delay_sec)

    session.close()

    summary = f"""
    ┌─────────────────────────────────────────────────────────────┐
    │                    Spam Attack Completed!                    │
    ├─────────────────────────────────────────────────────────────┤
    │  ✅ Successful Sends: {stats.sent:<37} │
    │  ⚠️ Rate Limits Hit:  {stats.rate_limited:<37} │
    │  ❌ Failures:         {stats.failed:<37} │
    └─────────────────────────────────────────────────────────────┘
    """
    print(Colorate.Horizontal(Colors.green_to_cyan, summary))

def feature_text_spammer():
    clear_screen()
    print_banner()
    print(Colorate.Horizontal(Colors.cyan_to_blue, "  --- Option 1: Fast Text Spammer ---\n"))

    webhook_url = get_input("Enter Webhook URL > ").strip()
    if not webhook_url:
        print(Colorate.Horizontal(Colors.red_to_yellow, "[-] Webhook URL cannot be empty."))
        time.sleep(1.5)
        return

    message = get_input("Enter Message Text > ")
    url_input = get_input("Optional URL / Link to attach > ").strip()
    username = get_input("Custom Username (Leave blank for default) > ").strip()
    avatar_url = get_input("Custom Avatar URL (Leave blank for default) > ").strip()

    print(Colorate.Horizontal(Colors.blue_to_cyan, "\nPing Option: [0] None | [1] @everyone | [2] @here"))
    ping_choice = get_int_input("Choice > ", default=0)
    
    if url_input:
        message = f"{message}\n{url_input}" if message else url_input

    if ping_choice == 1 and "@everyone" not in message:
        message = f"@everyone {message}"
    elif ping_choice == 2 and "@here" not in message:
        message = f"@here {message}"

    count = get_int_input("How Many Messages > ", default=10)
    delay = get_float_input("Delay in Ms (0 = no delay, e.g. 0.1 or 50) > ", default=0.0)

    payload = {"content": message}
    if username:
        payload["username"] = username
    if avatar_url:
        payload["avatar_url"] = avatar_url

    run_spammer(webhook_url, payload, count, delay)

def feature_url_spammer():
    clear_screen()
    print_banner()
    print(Colorate.Horizontal(Colors.cyan_to_blue, "  --- Option 2: URL / Image / GIF Spammer ---\n"))

    webhook_url = get_input("Enter Webhook URL > ").strip()
    if not webhook_url:
        print(Colorate.Horizontal(Colors.red_to_yellow, "[-] Webhook URL cannot be empty."))
        time.sleep(1.5)
        return

    target_url = get_input("Enter Target URL / Image / GIF Link > ").strip()
    if not target_url:
        print(Colorate.Horizontal(Colors.red_to_yellow, "[-] Target URL cannot be empty."))
        time.sleep(1.5)
        return

    caption = get_input("Accompanying Caption / Message (Optional) > ").strip()
    username = get_input("Custom Username (Leave blank for default) > ").strip()
    avatar_url = get_input("Custom Avatar URL (Leave blank for default) > ").strip()

    print(Colorate.Horizontal(Colors.blue_to_cyan, "\nPing Option: [0] None | [1] @everyone | [2] @here"))
    ping_choice = get_int_input("Choice > ", default=0)

    content = f"{caption}\n{target_url}" if caption else target_url
    if ping_choice == 1 and "@everyone" not in content:
        content = f"@everyone {content}"
    elif ping_choice == 2 and "@here" not in content:
        content = f"@here {content}"

    count = get_int_input("How Many Messages > ", default=10)
    delay = get_float_input("Delay in Ms (0 = no delay, e.g. 0.1 or 50) > ", default=0.0)

    payload = {"content": content}
    if username:
        payload["username"] = username
    if avatar_url:
        payload["avatar_url"] = avatar_url

    run_spammer(webhook_url, payload, count, delay)

def feature_webhook_info():
    clear_screen()
    print_banner()
    print(Colorate.Horizontal(Colors.cyan_to_blue, "  --- Option 3: Webhook Info Lookup ---\n"))

    webhook_url = get_input("Enter Webhook URL > ").strip()
    if not webhook_url:
        print(Colorate.Horizontal(Colors.red_to_yellow, "[-] Webhook URL cannot be empty."))
        time.sleep(1.5)
        return

    try:
        session = requests.Session()
        response, was_rate_limited = safe_request(session, "GET", webhook_url, timeout=10)
        session.close()
        
        if response.status_code == 200:
            data = response.json()
            info = f"""
            ┌─────────────────────────────────────────────────────────────┐
            │                     Webhook Details                         │
            ├─────────────────────────────────────────────────────────────┤
            │  📌 Name:        {str(data.get('name', 'N/A')):<42} │
            │  🆔 Webhook ID:  {str(data.get('id', 'N/A')):<42} │
            │  💬 Channel ID:  {str(data.get('channel_id', 'N/A')):<42} │
            │  🏰 Guild ID:    {str(data.get('guild_id', 'N/A')):<42} │
            │  🖼️ Avatar Hash: {str(data.get('avatar', 'None')):<42} │
            │  🔑 Token:       {str(data.get('token', 'N/A'))[:25] + '...':<42} │
            └─────────────────────────────────────────────────────────────┘
            """
            print(Colorate.Horizontal(Colors.green_to_cyan, info))
        else:
            print(Colorate.Horizontal(Colors.red_to_purple, f"[-] Webhook lookup failed. Status Code: {response.status_code}"))
    except Exception as e:
        print(Colorate.Horizontal(Colors.red_to_purple, f"[-] Error looking up webhook: {e}"))

    get_input("\nPress Enter to return to main menu...")

def feature_embed_spammer():
    clear_screen()
    print_banner()
    print(Colorate.Horizontal(Colors.cyan_to_blue, "  --- Option 4: Custom Embed Spammer ---\n"))

    webhook_url = get_input("Enter Webhook URL > ").strip()
    if not webhook_url:
        print(Colorate.Horizontal(Colors.red_to_yellow, "[-] Webhook URL cannot be empty."))
        time.sleep(1.5)
        return

    embed_title = get_input("Embed Title > ")
    embed_desc = get_input("Embed Description > ")
    color_hex = get_input("Color Hex (e.g. 5865F2, press Enter for default) > ").strip().replace("#", "")
    
    color_int = 0x5865F2
    if color_hex:
        try:
            color_int = int(color_hex, 16)
        except ValueError:
            color_int = 0x5865F2

    footer_text = get_input("Footer Text (Optional) > ").strip()
    image_url = get_input("Image / Media URL (Optional) > ").strip()

    username = get_input("Custom Username (Optional) > ").strip()
    avatar_url = get_input("Custom Avatar URL (Optional) > ").strip()

    count = get_int_input("How Many Messages > ", default=5)
    delay = get_float_input("Delay in Ms (0 = no delay, e.g. 0.1 or 50) > ", default=0.0)

    embed_obj = {
        "title": embed_title,
        "description": embed_desc,
        "color": color_int
    }
    if footer_text:
        embed_obj["footer"] = {"text": footer_text}
    if image_url:
        embed_obj["image"] = {"url": image_url}

    payload = {"embeds": [embed_obj]}
    if username:
        payload["username"] = username
    if avatar_url:
        payload["avatar_url"] = avatar_url

    run_spammer(webhook_url, payload, count, delay)

def feature_delete_webhook():
    clear_screen()
    print_banner()
    print(Colorate.Horizontal(Colors.cyan_to_blue, "  --- Option 5: Delete Webhook ---\n"))

    webhook_url = get_input("Enter Webhook URL to Delete > ").strip()
    if not webhook_url:
        print(Colorate.Horizontal(Colors.red_to_yellow, "[-] Webhook URL cannot be empty."))
        time.sleep(1.5)
        return

    confirm = get_input("Are you sure you want to delete this Webhook? (y/n) > ").strip().lower()
    if confirm != 'y':
        print(Colorate.Horizontal(Colors.red_to_yellow, "[-] Operation cancelled."))
        time.sleep(1.5)
        return

    try:
        session = requests.Session()
        response, was_rate_limited = safe_request(session, "DELETE", webhook_url, timeout=10)
        session.close()
        
        if response.status_code in (200, 204):
            print(Colorate.Horizontal(Colors.green_to_cyan, "\n[+] Webhook deleted successfully!"))
        else:
            print(Colorate.Horizontal(Colors.red_to_purple, f"\n[-] Failed to delete webhook. Status Code: {response.status_code}"))
    except Exception as e:
        print(Colorate.Horizontal(Colors.red_to_purple, f"\n[-] Error deleting webhook: {e}"))

    get_input("\nPress Enter to return to main menu...")

def main():
    set_title()
    while True:
        clear_screen()
        print_banner()
        print_menu()

        choice = get_int_input("Select Option > ", default=0)

        if choice == 1:
            feature_text_spammer()
            get_input("\nPress Enter to continue...")
        elif choice == 2:
            feature_url_spammer()
            get_input("\nPress Enter to continue...")
        elif choice == 3:
            feature_webhook_info()
        elif choice == 4:
            feature_embed_spammer()
            get_input("\nPress Enter to continue...")
        elif choice == 5:
            feature_delete_webhook()
        elif choice == 6:
            print(Colorate.Horizontal(Colors.blue_to_cyan, "\nThank you for using ryuga Webhook Suite. Goodbye!"))
            sys.exit(0)
        else:
            print(Colorate.Horizontal(Colors.red_to_yellow, "[-] Invalid choice. Please select 1-6."))
            time.sleep(1.2)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nExiting...")
        sys.exit(0)
