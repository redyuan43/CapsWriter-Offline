#!/bin/bash
# CapsWriter-Offline Linux 虚拟环境安装脚本

echo "========================================="
echo "CapsWriter-Offline 虚拟环境安装"
echo "========================================="
echo ""

# 检查是否在项目目录
if [ ! -f "http_api_server.py" ]; then
    echo "错误: 请在项目根目录运行此脚本"
    exit 1
fi

# 1. 提示安装系统依赖
echo "第一步: 安装系统依赖"
echo "========================================="
echo "请运行以下命令安装系统依赖（需要输入密码）："
echo ""
echo "sudo apt-get update"
echo "sudo apt-get install -y python3-venv python3-dev xclip ffmpeg portaudio19-dev build-essential"
echo ""
read -p "已经安装系统依赖了吗？(y/n) " -n 1 -r
echo
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    echo "请先安装系统依赖，然后重新运行此脚本"
    exit 1
fi

# 2. 创建虚拟环境
echo ""
echo "第二步: 创建 Python 虚拟环境"
echo "========================================="
if [ -d "venv" ] && [ -f "venv/bin/activate" ]; then
    echo "✓ 虚拟环境已存在且有效"
else
    if [ -d "venv" ]; then
        echo "检测到残余或损坏的虚拟环境，正在清理并重新创建..."
        rm -rf venv
    fi
    echo "正在创建虚拟环境..."
    python3 -m venv venv
    if [ $? -ne 0 ]; then
        echo "❌ 创建虚拟环境失败"
        echo "请确保已安装: sudo apt-get install python3-venv"
        exit 1
    fi
    echo "✓ 虚拟环境创建成功"
fi

# 3. 激活虚拟环境
echo ""
echo "第三步: 激活虚拟环境并安装依赖"
echo "========================================="
source venv/bin/activate

# 4. 升级 pip
echo "升级 pip..."
pip install --upgrade pip

# 5. 安装服务端依赖
echo ""
echo "安装服务端依赖..."
pip install -r requirements-http.txt -i https://mirror.sjtu.edu.cn/pypi/web/simple

# 6. 安装客户端依赖
echo ""
echo "安装客户端依赖..."
pip install -r requirements-client.txt -i https://mirror.sjtu.edu.cn/pypi/web/simple

echo ""
echo "========================================="
echo "✓ 安装完成！"
echo "========================================="
echo ""
echo "使用虚拟环境运行："
echo ""
echo "1. 启动服务端："
echo "   source venv/bin/activate"
echo "   python http_api_server.py"
echo ""
echo "2. 启动客户端（新终端窗口）："
echo "   source venv/bin/activate"
echo "   sudo venv/bin/python core_client.py"
echo ""
echo "或者使用启动脚本（见下方创建的 start.sh）"
echo ""

# 创建启动脚本
cat > start.sh << 'EOF'
#!/bin/bash
# CapsWriter-Offline 启动脚本

cd "$(dirname "$0")"

# 检查虚拟环境
if [ ! -d "venv" ] || [ ! -f "venv/bin/activate" ]; then
    echo "错误: 虚拟环境不完整或不存在，请运行 ./install_venv.sh 重新安装"
    exit 1
fi

echo "正在启动 CapsWriter-Offline..."
echo ""
echo "服务端和客户端将在两个窗口中启动"
echo "按 Ctrl+C 可以停止"
echo ""

# 启动服务端（后台）
source venv/bin/activate
python http_api_server.py &
SERVER_PID=$!

echo "服务端已启动 (PID: $SERVER_PID)"
echo "等待 5 秒让服务端初始化..."
sleep 5

# 启动客户端（需要 sudo）
echo ""
echo "正在启动客户端（需要 root 权限）..."
sudo venv/bin/python core_client.py

# 清理
kill $SERVER_PID 2>/dev/null
EOF

chmod +x start.sh

echo "已创建 start.sh 启动脚本"
echo ""
