# RevWave Simulator

一个运行在 Windows 上的实时发动机声浪模拟器。项目使用 Python 合成并混合多层发动机音色，可通过 Xbox 手柄或界面控制油门、刹车和变速箱。

## 功能

- 实时模拟发动机转速、负载与声浪变化
- 支持自动挡和手动挡
- 支持 Xbox 手柄与界面控制
- 内置多种车辆风格预设
- 支持自定义 WAV 循环采样
- 自动跟随 Windows 默认音频输出设备

## 运行环境

- Windows 10/11
- Python 3.10 或更高版本

## 快速开始

直接双击 `启动声浪Demo.bat`。首次运行会自动创建虚拟环境并安装依赖。

也可以在 PowerShell 中手动运行：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

没有手柄时，可在程序中启用电脑控制模式进行体验。

## 自定义声音

将循环音频放入 `assets/`：

```text
assets/idle.wav
assets/low.wav
assets/mid.wav
assets/high.wav
assets/redline.wav
```

如果没有提供音频素材，程序会使用内置合成音色。

## 说明

本项目是独立的 PC 端实验性实现，车辆预设为合成风格，并非真实车辆录音复刻。

## License

[MIT](LICENSE)
