# 选用轻量级的 Python 基础镜像 (slim 版本体积小且兼容性好)
FROM python:3.10-slim

# 安装 Git (核心需求) 并清理缓存以减小镜像体积
RUN apt-get update && \
    apt-get install -y git && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

# 设置容器内的工作目录
WORKDIR /app

# 先拷贝依赖文件并安装 (利用 Docker 缓存加速后续构建)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 拷贝你的 FastAPI 业务代码 (我们下一步要写的 main.py)
COPY main.py .

# 暴露组长提到的 FastAPI 默认端口 8000 
EXPOSE 8000

# 容器启动命令：把代码作为启动命令来运行 
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]