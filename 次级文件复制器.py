import os
import ctypes
import ctypes.wintypes as wintypes
import win32clipboard
import win32con
import threading
import time
from pynput import keyboard

# 文件剪贴板格式
CF_HDROP = 15

# 定义 DROPFILES 结构
class DROPFILES(ctypes.Structure):
    _fields_ = [
        ("pFiles", ctypes.c_uint32),
        ("pt", ctypes.c_long * 2),
        ("fNC", ctypes.c_int32),
        ("fWide", ctypes.c_int32),
    ]

# Windows API 配置
kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
SIZE_T = ctypes.c_size_t

kernel32.GlobalAlloc.argtypes = [wintypes.UINT, SIZE_T]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = wintypes.LPVOID
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalUnlock.restype = wintypes.BOOL
kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalFree.restype = wintypes.HGLOBAL
kernel32.RtlMoveMemory.argtypes = [wintypes.LPVOID, wintypes.LPCVOID, SIZE_T]
kernel32.RtlMoveMemory.restype = None

def set_clipboard_files(file_paths):
    """将文件列表放入剪贴板（CF_HDROP 格式，支持 Unicode）"""
    if not file_paths:
        raise ValueError("文件列表不能为空")

    files_str = '\0'.join(file_paths) + '\0\0'
    files_buffer = files_str.encode('utf-16-le')
    files_size = len(files_buffer)

    struct_size = ctypes.sizeof(DROPFILES)
    total_size = struct_size + files_size

    clipboard_opened = False
    hglb = None

    try:
        win32clipboard.OpenClipboard()
        clipboard_opened = True
        win32clipboard.EmptyClipboard()

        hglb = kernel32.GlobalAlloc(win32con.GMEM_MOVEABLE | win32con.GMEM_ZEROINIT,
                                     SIZE_T(total_size))
        if not hglb:
            raise ctypes.WinError(ctypes.get_last_error(), "内存分配失败")

        pmem = kernel32.GlobalLock(hglb)
        if not pmem:
            kernel32.GlobalFree(hglb)
            raise ctypes.WinError(ctypes.get_last_error(), "内存锁定失败")

        try:
            dropfiles = DROPFILES()
            dropfiles.pFiles = struct_size
            dropfiles.pt = (0, 0)
            dropfiles.fNC = 0
            dropfiles.fWide = 1

            ctypes.memmove(pmem, ctypes.byref(dropfiles), struct_size)
            files_dest = ctypes.c_char_p(pmem + struct_size)
            ctypes.memmove(files_dest, files_buffer, files_size)
        finally:
            kernel32.GlobalUnlock(hglb)

        win32clipboard.SetClipboardData(CF_HDROP, hglb)
        hglb = None  # 所有权已转移

    except Exception as e:
        print(f"❌ 剪贴板设置失败：{e}")
        if hglb:
            kernel32.GlobalFree(hglb)
        raise
    finally:
        if clipboard_opened:
            win32clipboard.CloseClipboard()

class BatchFileCopier:
    """管理批量复制的状态和操作，支持自动粘贴"""
    def __init__(self, folder_path, batch_size):
        self.folder_path = folder_path
        self.batch_size = batch_size
        self.all_files = []
        self.index = 0
        self.total = 0
        self.lock = threading.Lock()
        self.listener = None
        self.running = True
        self.timer = None  # 自动循环定时器
        self.keyboard_controller = keyboard.Controller()  # 用于模拟按键

        self._load_files()

    def _load_files(self):
        """加载文件夹中的所有文件"""
        if not os.path.isdir(self.folder_path):
            raise ValueError(f"文件夹路径无效: {self.folder_path}")

        for f in os.listdir(self.folder_path):
            full_path = os.path.abspath(os.path.join(self.folder_path, f))
            if os.path.isfile(full_path):
                self.all_files.append(full_path)

        self.total = len(self.all_files)
        if self.total == 0:
            raise ValueError("该文件夹下没有可复制的文件。")

        print(f"✅ 共找到 {self.total} 个文件，每次复制 {self.batch_size} 个")
        print("📢 全局监听已启动，请在任意窗口：")
        print("   - 按 Enter 手动复制下一批（仅复制到剪贴板）")
        print("   - 按 Esc 退出程序")
        print("🤖 自动模式即将开始（延迟3秒）...\n")

    def simulate_paste_and_enter(self):
        """模拟 Ctrl+V 粘贴，然后按 Enter"""
        try:
            # Ctrl+V
            self.keyboard_controller.press(keyboard.Key.ctrl)
            self.keyboard_controller.press('v')
            self.keyboard_controller.release('v')
            self.keyboard_controller.release(keyboard.Key.ctrl)
            time.sleep(0.1)  # 短暂等待，确保粘贴完成

            # Enter
            self.keyboard_controller.press(keyboard.Key.enter)
            self.keyboard_controller.release(keyboard.Key.enter)
            print("   ↪ 已模拟粘贴+回车")
        except Exception as e:
            print(f"⚠️ 模拟按键失败：{e}")

    def copy_next_batch(self, auto_paste=False):
        """复制下一批文件，可选是否自动粘贴"""
        with self.lock:
            if self.index >= self.total:
                self.stop()
                return

            end = min(self.index + self.batch_size, self.total)
            current_batch = self.all_files[self.index:end]

            print(f"\n📦 正在复制第 [{self.index+1}-{end}/{self.total}] 批文件：")
            for f in current_batch:
                print(f"  └─ {os.path.basename(f)}")

            try:
                set_clipboard_files(current_batch)
                print("✅ 本批文件已复制到剪贴板")
                self.index = end

                # 如果启用自动粘贴，则模拟粘贴+回车
                if auto_paste:
                    self.simulate_paste_and_enter()

            except Exception as e:
                print(f"❌ 复制失败：{e}")
                # 失败时不更新索引，但自动循环可能仍会继续，这里简单处理：停止自动循环
                self.stop()

    def auto_copy(self):
        """自动复制下一批（带粘贴），由定时器调用"""
        if not self.running:
            return
        self.copy_next_batch(auto_paste=True)
        if self.running and self.index < self.total:
            # 安排下一次自动复制（间隔1秒）
            self.timer = threading.Timer(1.0, self.auto_copy)
            self.timer.start()

    def start_auto_loop(self):
        """启动自动循环（延迟3秒后开始）"""
        print("⏳ 程序将在3秒后自动启动，请将目标窗口置于前台...")
        if self.index < self.total:
            self.timer = threading.Timer(3.0, self.auto_copy)
            self.timer.start()

    def stop(self):
        """停止所有操作，退出程序"""
        with self.lock:
            if not self.running:
                return
            self.running = False
            if self.timer:
                self.timer.cancel()
                self.timer = None
            if self.listener:
                self.listener.stop()
            print("\n🛑 程序已停止")

    def on_press(self, key):
        """键盘按下事件回调"""
        try:
            if key == keyboard.Key.esc:
                self.stop()
                return False  # 停止监听器

            if key == keyboard.Key.enter:
                # 手动触发：仅复制到剪贴板，不自动粘贴
                self.copy_next_batch(auto_paste=False)

        except AttributeError:
            pass

    def start_listener(self):
        """启动键盘监听（非阻塞）"""
        self.listener = keyboard.Listener(on_press=self.on_press)
        self.listener.start()

    def wait_for_stop(self):
        """等待程序结束（阻塞主线程）"""
        if self.listener:
            self.listener.join()

def main():
    try:
        folder = input("请输入要复制文件的文件夹路径：").strip().strip('"')
        while True:
            n_input = input("请输入每次复制的文件个数（默认5）：").strip()
            if not n_input:
                n = 5
                break
            try:
                n = int(n_input)
                if n <= 0:
                    print("❌ 请输入正整数！")
                    continue
                break
            except ValueError:
                print("❌ 输入无效，请输入数字！")

        copier = BatchFileCopier(folder, n)
        copier.start_listener()
        copier.start_auto_loop()  # 启动带延迟的自动循环
        copier.wait_for_stop()

    except KeyboardInterrupt:
        print("\n\n🛑 用户中断操作，程序退出")
    except Exception as e:
        print(f"\n❌ 程序运行出错：{e}")

if __name__ == "__main__":
    main()