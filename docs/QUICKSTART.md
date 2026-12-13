# CommDoctor 快速启动指南

## 自动启动（推荐）

双击根目录的 `start.bat` 文件，将自动启动前后端服务。

- 后端API: http://127.0.0.1:8000
- 前端页面: http://localhost:5173

## 手动启动

### 启动后端

```bash
cd backend
venv\Scripts\activate
python main.py
```

后端将在 http://127.0.0.1:8000 运行。

### 启动前端

```bash
cd frontend
npm run dev
```

前端将在 http://localhost:5173 运行。

## 测试

### 后端测试

```bash
cd backend
venv\Scripts\activate
pytest -v
```

### 前端测试

前端使用真实后端API进行集成测试，确保后端运行后访问前端页面验证功能。

## 使用说明

1. 访问 http://localhost:5173
2. 调整 Eb/N0 参数（信噪比）
3. 选择仿真比特数
4. 可选：设置随机种子以复现结果
5. 点击"开始仿真"
6. 查看理论BER、实测BER和接收信号可视化

## 参数说明

- **Eb/N0**: 每比特能量与噪声功率谱密度之比（dB）
- **仿真比特数**: 传输的总比特数，数量越大统计越准确
- **随机种子**: 固定种子可以复现相同的仿真结果

## 预期行为

- **低SNR (0-5dB)**: 实测BER较高，误码明显
- **中等SNR (6-10dB)**: 实测BER与理论BER较接近
- **高SNR (>15dB)**: 实测BER可能为0（样本量不足以观察到误码）

## 故障排除

### 后端无法启动
- 检查Python虚拟环境是否正确创建
- 运行 `pip install -r requirements.txt` 重新安装依赖

### 前端无法启动
- 确保Node.js已安装
- 运行 `npm install` 重新安装依赖

### 前端无法连接后端
- 确保后端服务已启动（http://127.0.0.1:8000/health 应返回正常）
- 检查CORS配置是否正确
