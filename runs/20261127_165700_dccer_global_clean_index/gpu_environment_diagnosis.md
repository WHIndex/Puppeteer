# GPU环境诊断

状态：`HOST_GPU_AVAILABLE_SANDBOX_DEVICE_MAPPING_ABSENT`。

受限执行沙箱内没有`/dev/nvidia*`，所以`nvidia-smi`、NVML和`torch.cuda.is_available()`失败；宿主机检查显示两张NVIDIA H100 PCIe、Driver 570.124.06正常，PyTorch 2.5.1+cu124识别2卡，小型CUDA矩阵乘法通过。无需卸载驱动或重启机器。持久化GPU服务必须在宿主用户systemd环境运行。
