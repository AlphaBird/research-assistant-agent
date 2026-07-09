#!/bin/bash
cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
    echo "首次运行，正在创建虚拟环境并安装依赖..."
    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
else
    source .venv/bin/activate
fi

if [ ! -f ".env" ]; then
    echo "请先配置 .env 文件（参考 .env.example），设置 CURSOR_API_KEY"
    exit 1
fi

if ! grep -q '^CURSOR_API_KEY=.\+' .env 2>/dev/null; then
    echo "请在 .env 中设置 CURSOR_API_KEY（Cursor Dashboard → Integrations）"
    exit 1
fi

echo "启动服务: http://localhost:8099"
python main.py
