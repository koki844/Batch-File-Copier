# Batch-File-Copier
一款基于 Windows 平台的批量文件复制工具，支持自动批量复制 + 模拟粘贴、手动快捷键触发复制，通过剪贴板 CF_HDROP 格式实现原生文件复制效果，适配任意支持文件粘贴的 Windows 程序，解决大文件夹分批复制文件的繁琐问题，尤其是微信一次只能发9张图
├── set_clipboard_files()  # 核心：将文件列表写入剪贴板（CF_HDROP格式）
├── BatchFileCopier  # 主类：管理批量复制状态和所有操作
│   ├── _load_files()       # 加载文件夹内所有文件，校验路径
│   ├── simulate_paste_and_enter()  # 模拟Ctrl+V粘贴和Enter按键
│   ├── copy_next_batch()   # 复制下一批文件，支持自动/手动模式
│   ├── auto_copy()         # 自动循环复制逻辑，定时器调用
│   ├── start_auto_loop()   # 3秒延迟启动自动循环
│   ├── stop()              # 停止所有操作，释放资源
│   ├── on_press()          # 键盘按键回调，处理Enter/Esc
│   ├── start_listener()    # 启动全局键盘监听
│   ├── wait_for_stop()     # 主线程等待程序退出
└── main()  # 程序入口：接收用户输入，初始化并启动程序
