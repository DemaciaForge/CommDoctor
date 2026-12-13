"""
BPSK通信系统仿真模块

实现BPSK调制、AWGN信道、硬判决解调和误码率计算
"""

import numpy as np
from scipy.special import erfc


class BPSKSimulator:
    """BPSK通信系统仿真器"""

    def __init__(self, seed: int = None):
        """
        初始化仿真器

        Args:
            seed: 随机种子，用于结果可复现
        """
        self.rng = np.random.default_rng(seed)
        self.seed = seed

    def generate_bits(self, n_bits: int) -> np.ndarray:
        """
        生成随机比特序列

        Args:
            n_bits: 比特数量

        Returns:
            长度为n_bits的0/1比特数组
        """
        return self.rng.integers(0, 2, size=n_bits, dtype=np.int32)

    def modulate_bpsk(self, bits: np.ndarray) -> np.ndarray:
        """
        BPSK调制：0 -> -1, 1 -> +1

        Args:
            bits: 输入比特序列(0/1)，支持整数或布尔数组

        Returns:
            BPSK符号序列(±1)

        Raises:
            ValueError: 输入包含非0/1值或不支持的类型
        """
        # F04修复：实施严格dtype白名单策略
        # 步骤1：转换为数组（不进行强制类型转换）
        bits_array = np.asarray(bits)

        # 步骤2：检查dtype.kind是否在白名单内（i=有符号整数, u=无符号整数, b=布尔）
        if bits_array.dtype.kind not in ('i', 'u', 'b'):
            # 提供明确的错误信息
            dtype_name = str(bits_array.dtype)
            if np.issubdtype(bits_array.dtype, np.complexfloating):
                raise ValueError("Complex numbers are not supported. Bits must be 0 or 1 (integer or boolean).")
            elif bits_array.dtype == object:
                raise ValueError("Object dtype arrays are not supported. Bits must be 0 or 1 (integer or boolean).")
            elif np.issubdtype(bits_array.dtype, np.str_) or np.issubdtype(bits_array.dtype, np.bytes_):
                raise ValueError("String inputs are not supported. Bits must be 0 or 1 (integer or boolean).")
            elif np.issubdtype(bits_array.dtype, np.floating):
                raise ValueError("Float inputs not allowed (including 0.0, 1.0). Bits must be integer or boolean.")
            elif np.issubdtype(bits_array.dtype, np.datetime64):
                raise ValueError(f"Datetime dtype '{dtype_name}' is not supported. Bits must be 0 or 1 (integer or boolean).")
            elif np.issubdtype(bits_array.dtype, np.timedelta64):
                raise ValueError(f"Timedelta dtype '{dtype_name}' is not supported. Bits must be 0 or 1 (integer or boolean).")
            elif bits_array.dtype.names is not None:
                # 结构化数组（包含字段名）
                raise ValueError(f"Structured dtype with fields {bits_array.dtype.names} is not supported. Bits must be 0 or 1 (integer or boolean).")
            else:
                raise ValueError(f"Unsupported dtype '{dtype_name}'. Bits must be integer (int8-64, uint8-64) or boolean.")

        # 步骤3：对整数类型，在任何转换之前检查所有元素必须为0或1
        if bits_array.dtype.kind in ('i', 'u'):
            if not np.all((bits_array == 0) | (bits_array == 1)):
                invalid_mask = (bits_array != 0) & (bits_array != 1)
                if np.any(invalid_mask):
                    invalid_values = bits_array[invalid_mask]
                    # 显示前几个非法值
                    sample = invalid_values[:5].tolist() if len(invalid_values) > 5 else invalid_values.tolist()
                    raise ValueError(f"Input bits must contain only 0 or 1, found invalid values: {sample}")

        # 步骤4：安全转换为int32
        bits_int = bits_array.astype(np.int32)

        # 步骤5：最终验证（布尔类型的检查）
        if not np.all((bits_int == 0) | (bits_int == 1)):
            raise ValueError("Input bits must contain only 0 or 1")

        # 步骤6：映射到-1和+1
        return 2 * bits_int - 1

    def add_awgn(self, symbols: np.ndarray, eb_n0_db: float) -> np.ndarray:
        """
        添加加性高斯白噪声

        Args:
            symbols: 发送符号序列
            eb_n0_db: Eb/N0 (dB)

        Returns:
            接收信号 = 发送符号 + 噪声

        Raises:
            ValueError: 符号序列包含非有限值、为复数、为空，或Eb/N0为非有限值或溢出
        """
        # P2-5修复：验证输入不是复数（必须在有限性检查之前）
        symbols_array = np.asarray(symbols)
        if np.iscomplexobj(symbols_array):
            raise ValueError("symbols must be real-valued (complex dtype not supported)")

        # P2-F01修复：拒绝空数组
        if symbols_array.size == 0:
            raise ValueError("symbols cannot be empty")

        # AUD4-01修复：验证输入信号有限性
        if not np.all(np.isfinite(symbols_array)):
            raise ValueError("symbols must contain only finite values (not NaN or Infinity)")

        # P2-F03修复：验证Eb/N0不是复数（必须在finite检查之前）
        if isinstance(eb_n0_db, (np.complexfloating, complex)):
            raise ValueError("eb_n0_db must be real-valued (complex numbers not supported)")
        # 转换后再检查复数（防止np.asarray转换丢失虚部）
        eb_n0_check = np.asarray(eb_n0_db)
        if np.iscomplexobj(eb_n0_check):
            raise ValueError("eb_n0_db must be real-valued (complex dtype not supported)")

        # AUD4-01修复：验证Eb/N0有限性
        if not np.isfinite(eb_n0_db):
            raise ValueError("eb_n0_db must be a finite number (not NaN or Infinity)")

        # AUD4-03修复：使用数学稳定的公式计算噪声标准差
        # 原公式: noise_std = sqrt(1 / (2 * 10^(Eb/N0_dB/10)))
        # 稳定公式: noise_std = sqrt(1/2) * 10^(-Eb/N0_dB/20)
        # 这样避免先计算巨大的正指数再求倒数
        try:
            # sqrt(1/2) ≈ 0.7071067811865476
            noise_std = np.sqrt(0.5) * (10.0 ** (-eb_n0_db / 20.0))

            # 验证结果有限且为正
            if not np.isfinite(noise_std):
                raise ValueError(f"Computed noise_std is not finite for eb_n0_db={eb_n0_db}")
            if noise_std <= 0:
                raise ValueError(f"Computed noise_std is not positive for eb_n0_db={eb_n0_db}")

        except (OverflowError, FloatingPointError) as e:
            raise ValueError(f"eb_n0_db={eb_n0_db} exceeds computational range") from e

        noise = self.rng.normal(0, noise_std, size=symbols_array.shape)
        return symbols_array + noise

    def demodulate_bpsk(self, received: np.ndarray) -> np.ndarray:
        """
        BPSK硬判决解调：>0 -> 1, <=0 -> 0

        Args:
            received: 接收信号

        Returns:
            解调比特序列(0/1)

        Raises:
            ValueError: 接收信号包含非有限值或为复数或为空
        """
        # P2-5修复：验证输入不是复数（必须在有限性检查之前）
        received_array = np.asarray(received)
        if np.iscomplexobj(received_array):
            raise ValueError("received signal must be real-valued (complex dtype not supported)")

        # P2-F01修复：拒绝空数组
        if received_array.size == 0:
            raise ValueError("received signal cannot be empty")

        # AUD4-01修复：验证接收信号有限性
        if not np.all(np.isfinite(received_array)):
            raise ValueError("received signal must contain only finite values (not NaN or Infinity)")

        return (received_array > 0).astype(np.int32)

    def calculate_ber_theoretical(self, eb_n0_db: float) -> float:
        """
        计算理论误码率

        公式: Pb = 0.5 * erfc(sqrt(10^(Eb/N0_dB/10)))

        Args:
            eb_n0_db: Eb/N0 (dB)

        Returns:
            理论BER

        Raises:
            ValueError: Eb/N0为非有限值、复数或溢出
        """
        # P2-F03修复：验证Eb/N0不是复数（必须在finite检查之前）
        if isinstance(eb_n0_db, (np.complexfloating, complex)):
            raise ValueError("eb_n0_db must be real-valued (complex numbers not supported)")
        # 转换后再检查复数（防止np.asarray转换丢失虚部）
        eb_n0_check = np.asarray(eb_n0_db)
        if np.iscomplexobj(eb_n0_check):
            raise ValueError("eb_n0_db must be real-valued (complex dtype not supported)")

        # AUD4-01修复：验证Eb/N0有限性
        if not np.isfinite(eb_n0_db):
            raise ValueError("eb_n0_db must be a finite number (not NaN or Infinity)")

        # P2-F02修复：使用稳定公式避免正指数溢出
        # 原公式: 10^(Eb/N0/10) 在大Eb/N0时会溢出
        # 等价变换: sqrt(10^(Eb/N0/10)) = 10^(Eb/N0/20)
        try:
            exponent = eb_n0_db / 20.0
            sqrt_eb_n0_linear = 10.0 ** exponent

            # 验证结果有限
            if not np.isfinite(sqrt_eb_n0_linear):
                raise ValueError(f"eb_n0_db={eb_n0_db} results in non-representable value")

            return 0.5 * erfc(sqrt_eb_n0_linear)
        except (OverflowError, FloatingPointError) as e:
            raise ValueError(f"eb_n0_db={eb_n0_db} exceeds computational range") from e

    def calculate_ber_measured(self, tx_bits: np.ndarray,
                               rx_bits: np.ndarray) -> tuple[float, int]:
        """
        计算实测误码率

        Args:
            tx_bits: 发送比特
            rx_bits: 接收比特

        Returns:
            (实测BER, 错误比特数)

        Raises:
            ValueError: 输入为空、非有限、形状不匹配或包含非法值
        """
        # AUD3-02修复：拒绝空数组
        tx_array = np.asarray(tx_bits)
        rx_array = np.asarray(rx_bits)

        if tx_array.size == 0:
            raise ValueError("tx_bits cannot be empty")
        if rx_array.size == 0:
            raise ValueError("rx_bits cannot be empty")

        # AUD3-06修复：验证shape一致性，防止广播
        if tx_array.ndim != 1:
            raise ValueError(f"tx_bits must be 1-dimensional, got shape {tx_array.shape}")
        if rx_array.ndim != 1:
            raise ValueError(f"rx_bits must be 1-dimensional, got shape {rx_array.shape}")

        if len(tx_array) != len(rx_array):
            raise ValueError(f"tx_bits and rx_bits must have same length, got {len(tx_array)} vs {len(rx_array)}")

        # AUD4-02修复：拒绝complex dtype（在检查0/1之前）
        if np.iscomplexobj(tx_array):
            raise ValueError("tx_bits must be real-valued (complex dtype not supported)")
        if np.iscomplexobj(rx_array):
            raise ValueError("rx_bits must be real-valued (complex dtype not supported)")

        # AUD3-01修复：验证发送比特合法性（0/1整数）
        if not np.all((tx_array == 0) | (tx_array == 1)):
            raise ValueError("tx_bits must contain only 0 or 1")

        # 验证接收比特合法性
        if not np.all((rx_array == 0) | (rx_array == 1)):
            raise ValueError("rx_bits must contain only 0 or 1")

        # 计算错误
        errors = np.sum(tx_array != rx_array)
        ber = errors / len(tx_array)

        # AUD3-06修复：验证BER在[0,1]范围内（防止广播错误）
        if not (0 <= ber <= 1):
            raise ValueError(f"Computed BER {ber} is outside valid range [0,1], possible input shape mismatch")

        return ber, int(errors)

    def demodulate_bpsk_with_threshold(self, received: np.ndarray,
                                       threshold: float = 0.0) -> np.ndarray:
        """
        BPSK硬判决解调，使用可调节门限

        Args:
            received: 接收信号
            threshold: 判决门限，默认为0

        Returns:
            解调比特序列(0/1)

        Raises:
            ValueError: 门限或接收信号包含非有限值、为空或为复数
        """
        # P2修复：拒绝非有限门限，包括NumPy复数标量
        if isinstance(threshold, (np.complexfloating, complex)):
            raise ValueError("threshold must be real-valued (complex numbers not supported)")
        if not isinstance(threshold, (int, float, np.number)) or not np.isfinite(threshold):
            raise ValueError("threshold must be a finite number (not NaN or Infinity)")

        # P2-2修复：拒绝空数组
        rx_array = np.asarray(received)
        if rx_array.size == 0:
            raise ValueError("received signals cannot be empty")

        # P2-5修复：拒绝复数输入，包括object数组
        if np.iscomplexobj(rx_array) or rx_array.dtype == object:
            raise ValueError("received signals must be real-valued (complex numbers not supported)")

        # P2修复：拒绝包含非有限值的接收信号
        if not np.all(np.isfinite(rx_array)):
            raise ValueError("received signals must contain only finite values (not NaN or Infinity)")

        return (rx_array > threshold).astype(np.int32)

    def add_dc_offset(self, signals: np.ndarray, dc_offset: float) -> np.ndarray:
        """
        添加DC偏移故障

        Args:
            signals: 输入信号
            dc_offset: DC偏移值

        Returns:
            添加DC偏移后的信号

        Raises:
            ValueError: dc_offset包含非有限值，或输入信号为复数/非有限
        """
        # P2修复：拒绝非有限dc_offset，包括NumPy复数标量
        if isinstance(dc_offset, (np.complexfloating, complex)):
            raise ValueError("dc_offset must be real-valued (complex numbers not supported)")
        if not isinstance(dc_offset, (int, float, np.number)) or not np.isfinite(dc_offset):
            raise ValueError("dc_offset must be a finite number (not NaN or Infinity)")

        # P2-5修复：拒绝复数信号
        sig_array = np.asarray(signals)
        if np.iscomplexobj(sig_array) or sig_array.dtype == object:
            raise ValueError("signals must be real-valued (complex numbers not supported)")

        # P2-F01修复：拒绝空数组
        if sig_array.size == 0:
            raise ValueError("signals cannot be empty")

        # AUD3-01修复：拒绝非有限信号
        if not np.all(np.isfinite(sig_array)):
            raise ValueError("signals must contain only finite values (not NaN or Infinity)")

        # P2-F04修复：将整数信号转换为float以防止加法回绕
        if np.issubdtype(sig_array.dtype, np.integer):
            sig_array = sig_array.astype(np.float64)

        # 执行加法
        result = sig_array + dc_offset

        # P2-4修复：检查加法结果溢出
        if result.size > 0 and not np.all(np.isfinite(result)):
            raise ValueError("DC offset addition resulted in overflow (non-finite values)")

        return result

    def calculate_rx_mean(self, rx_signals: np.ndarray) -> float:
        """
        计算接收信号均值（用于DC偏移估计）

        Args:
            rx_signals: 接收信号数组

        Returns:
            信号均值

        Raises:
            ValueError: 接收信号为空、包含非有限值或为复数类型
        """
        # P2-2修复：拒绝空数组
        rx_array = np.asarray(rx_signals)
        if rx_array.size == 0:
            raise ValueError("rx_signals cannot be empty")

        # P2-5修复：拒绝复数输入，包括object数组
        if np.iscomplexobj(rx_array) or rx_array.dtype == object:
            raise ValueError("rx_signals must be real-valued (complex numbers not supported)")

        # P2修复：拒绝包含非有限值的接收信号
        if not np.all(np.isfinite(rx_array)):
            raise ValueError("rx_signals must contain only finite values (not NaN or Infinity)")

        # P2-4修复：计算均值后检查结果有限性
        mean_val = np.mean(rx_array)
        if not np.isfinite(mean_val):
            raise ValueError("Calculated mean is not finite (possible overflow from extreme values)")

        return float(mean_val)

    def diagnose_dc_offset(self, rx_mean: float, n_samples: int,
                          noise_std: float) -> dict:
        """
        基于接收信号均值诊断DC偏移

        Args:
            rx_mean: 接收信号均值
            n_samples: 样本数量
            noise_std: 噪声标准差

        Returns:
            诊断结果字典

        Raises:
            ValueError: 任何参数包含非有限值，或样本数不合法
        """
        # P2修复：拒绝非有限参数，包括NumPy复数标量
        if isinstance(rx_mean, (np.complexfloating, complex)):
            raise ValueError("rx_mean must be real-valued (complex numbers not supported)")
        if not isinstance(rx_mean, (int, float, np.number)) or not np.isfinite(rx_mean):
            raise ValueError("rx_mean must be a finite number (not NaN or Infinity)")

        if isinstance(noise_std, (np.complexfloating, complex)):
            raise ValueError("noise_std must be real-valued (complex numbers not supported)")
        if not isinstance(noise_std, (int, float, np.number)) or not np.isfinite(noise_std):
            raise ValueError("noise_std must be a finite number (not NaN or Infinity)")
        if noise_std < 0:
            raise ValueError("noise_std must be non-negative")

        # P2-F04修复：拒绝或安全转换NumPy整数类型以防止回绕
        # NumPy固定宽度整数在平方时可能静默回绕
        if isinstance(noise_std, np.integer):
            # 转换为Python float以避免整数溢出
            noise_std = float(noise_std)

        # AUD3-03修复：明确拒绝Python bool类型
        if isinstance(n_samples, bool):
            raise ValueError("n_samples must be a true integer, not bool")

        # P2-3修复：验证样本数量
        if not isinstance(n_samples, (int, np.integer)):
            raise ValueError("n_samples must be an integer")
        if n_samples <= 0:
            raise ValueError("n_samples must be positive")

        # D组修复：修正标准误差公式
        # 对于独立BPSK符号 s ~ ±1（等概率）和AWGN n ~ N(0, sigma²)
        # 接收信号 r = s + n + d
        # 其中 Var(s) = 1, Var(n) = sigma²
        # 因此 SE(mean(r)) = sqrt((1 + sigma²) / N)

        # AUD4-03修复：使用安全的平方计算，捕获溢出
        try:
            noise_variance = noise_std * noise_std  # 使用乘法而非幂运算
            if not np.isfinite(noise_variance):
                raise ValueError("noise_std squared resulted in overflow")

            variance_per_sample = 1.0 + noise_variance  # Var(s) + Var(n)

        except (OverflowError, FloatingPointError) as e:
            raise ValueError(f"Variance calculation overflowed for noise_std={noise_std}") from e

        # AUD3-04修复：检查平方和方差计算的有限性
        if not np.isfinite(variance_per_sample):
            raise ValueError("Variance calculation resulted in overflow (non-finite value)")

        std_error = np.sqrt(variance_per_sample / n_samples)

        # 检查SE有限性
        if not np.isfinite(std_error):
            raise ValueError("Standard error calculation resulted in overflow (non-finite value)")

        # 使用3-sigma准则判断是否存在显著偏移
        threshold = 3 * std_error

        # 检查门限有限性
        if not np.isfinite(threshold):
            raise ValueError("Threshold calculation resulted in overflow (non-finite value)")

        has_offset = abs(rx_mean) > threshold
        confidence = "高" if abs(rx_mean) > 5 * std_error else "中" if has_offset else "低"

        diagnosis = {
            'has_dc_offset': bool(has_offset),  # A组修复：转换numpy.bool_为Python bool
            'estimated_offset': float(rx_mean),
            'confidence': confidence,
            'evidence': {
                'rx_mean': float(rx_mean),
                'std_error': float(std_error),
                'threshold_3sigma': float(threshold),
                'n_samples': int(n_samples)  # 确保整数也是Python类型
            }
        }

        # 生成中文诊断信息
        if has_offset:
            direction = "正向" if rx_mean > 0 else "负向"
            diagnosis['message'] = (
                f"检测到{direction}DC偏移。接收信号均值为{rx_mean:.4f}，"
                f"超过3σ阈值({threshold:.4f})。建议调整判决门限补偿此偏移。"
            )
            diagnosis['suggested_threshold'] = float(rx_mean)
        else:
            diagnosis['message'] = (
                f"未检测到显著DC偏移。接收信号均值为{rx_mean:.4f}，"
                f"在正常范围内(±{threshold:.4f})。"
            )
            diagnosis['suggested_threshold'] = 0.0

        return diagnosis

    def run_simulation(self, n_bits: int, eb_n0_db: float,
                       sample_size: int = 1000) -> dict:
        """
        运行完整BPSK通信仿真

        Args:
            n_bits: 仿真比特数
            eb_n0_db: Eb/N0 (dB)
            sample_size: 用于可视化的接收样本数量（避免返回全部数据）

        Returns:
            仿真结果字典
        """
        if n_bits <= 0:
            raise ValueError("n_bits must be positive")

        # 生成并调制
        tx_bits = self.generate_bits(n_bits)
        tx_symbols = self.modulate_bpsk(tx_bits)

        # 信道传输
        rx_signals = self.add_awgn(tx_symbols, eb_n0_db)

        # 解调
        rx_bits = self.demodulate_bpsk(rx_signals)

        # 计算BER
        ber_theoretical = self.calculate_ber_theoretical(eb_n0_db)
        ber_measured, n_errors = self.calculate_ber_measured(tx_bits, rx_bits)

        # 返回有限样本用于可视化
        sample_count = min(sample_size, n_bits)

        return {
            'eb_n0_db': eb_n0_db,
            'n_bits': n_bits,
            'n_errors': n_errors,
            'ber_theoretical': float(ber_theoretical),
            'ber_measured': float(ber_measured),
            'seed': self.seed,
            'rx_samples': rx_signals[:sample_count].tolist(),
            'tx_symbols_samples': tx_symbols[:sample_count].tolist(),
        }

    def run_fault_diagnosis_experiment(self, n_bits: int, eb_n0_db: float,
                                       dc_offset: float = 0.0,
                                       sample_size: int = 1000) -> dict:
        """
        运行故障诊断实验（配对实验，保证同一批数据）

        Args:
            n_bits: 仿真比特数
            eb_n0_db: Eb/N0 (dB)
            dc_offset: DC偏移值
            sample_size: 用于可视化的接收样本数量

        Returns:
            完整的实验结果，包含正常、故障和测量数据
        """
        # C组修复：验证数值参数
        if n_bits <= 0:
            raise ValueError("n_bits must be positive")
        if not isinstance(eb_n0_db, (int, float)) or not np.isfinite(eb_n0_db):
            raise ValueError("eb_n0_db must be a finite number (not NaN or Infinity)")
        if not isinstance(dc_offset, (int, float)) or not np.isfinite(dc_offset):
            raise ValueError("dc_offset must be a finite number (not NaN or Infinity)")
        if not isinstance(sample_size, (int, np.integer)) or sample_size <= 0:
            raise ValueError("sample_size must be a positive integer")

        # === 第一步：生成固定的发送数据和噪声 ===
        tx_bits = self.generate_bits(n_bits)
        tx_symbols = self.modulate_bpsk(tx_bits)

        # AUD4-03修复：使用数学稳定的公式计算噪声参数
        # 稳定公式: noise_std = sqrt(1/2) * 10^(-Eb/N0_dB/20)
        try:
            noise_std = np.sqrt(0.5) * (10.0 ** (-eb_n0_db / 20.0))

            # 验证结果有限且为正
            if not np.isfinite(noise_std):
                raise ValueError(f"Computed noise_std is not finite for eb_n0_db={eb_n0_db}")
            if noise_std <= 0:
                raise ValueError(f"Computed noise_std is not positive for eb_n0_db={eb_n0_db}")

        except (OverflowError, FloatingPointError) as e:
            raise ValueError(f"eb_n0_db={eb_n0_db} exceeds computational range") from e

        # 生成固定噪声
        noise = self.rng.normal(0, noise_std, size=tx_symbols.shape)

        # === 第二步：计算正常无故障状态 ===
        rx_normal = tx_symbols + noise
        rx_bits_normal = self.demodulate_bpsk(rx_normal)
        ber_normal, n_errors_normal = self.calculate_ber_measured(tx_bits, rx_bits_normal)

        # === 第三步：注入DC偏移故障 ===
        rx_with_fault = rx_normal + dc_offset  # 使用相同的发送符号和噪声
        rx_bits_with_fault = self.demodulate_bpsk(rx_with_fault)
        ber_with_fault, n_errors_with_fault = self.calculate_ber_measured(
            tx_bits, rx_bits_with_fault
        )

        # === 第四步：执行测量和诊断 ===
        rx_mean = self.calculate_rx_mean(rx_with_fault)
        diagnosis = self.diagnose_dc_offset(rx_mean, n_bits, noise_std)

        # === 第五步：初始修复（使用建议门限） ===
        suggested_threshold = diagnosis['suggested_threshold']
        rx_bits_repaired = self.demodulate_bpsk_with_threshold(
            rx_with_fault, suggested_threshold
        )
        ber_repaired, n_errors_repaired = self.calculate_ber_measured(
            tx_bits, rx_bits_repaired
        )

        # 返回有限样本用于可视化
        sample_count = min(sample_size, n_bits)

        # 计算理论BER（无故障情况）
        ber_theoretical = self.calculate_ber_theoretical(eb_n0_db)

        return {
            # 实验参数
            'eb_n0_db': eb_n0_db,
            'n_bits': n_bits,
            'dc_offset': float(dc_offset),
            'seed': self.seed,
            'noise_std': float(noise_std),

            # 正常无故障状态
            'normal': {
                'ber': float(ber_normal),
                'n_errors': int(n_errors_normal),
                'threshold': 0.0
            },

            # 故障注入后状态
            'with_fault': {
                'ber': float(ber_with_fault),
                'n_errors': int(n_errors_with_fault),
                'threshold': 0.0
            },

            # 测量与诊断
            'measurement': {
                'rx_mean': float(rx_mean),
                'noise_std': float(noise_std)
            },
            'diagnosis': diagnosis,

            # 修复后状态
            'repaired': {
                'ber': float(ber_repaired),
                'n_errors': int(n_errors_repaired),
                'threshold': float(suggested_threshold)
            },

            # 理论参考
            'ber_theoretical': float(ber_theoretical),

            # 可视化样本
            'samples': {
                'tx_symbols': tx_symbols[:sample_count].tolist(),
                'rx_normal': rx_normal[:sample_count].tolist(),
                'rx_with_fault': rx_with_fault[:sample_count].tolist()
            },

            # E组修复：返回完整数据用于API层缓存
            # 注意：此字段仅供API层使用，不应序列化返回给客户端
            '_tx_bits': tx_bits,
            '_rx_with_fault': rx_with_fault
        }

    def apply_custom_threshold(self, tx_bits: np.ndarray, rx_signals: np.ndarray,
                               threshold: float) -> dict:
        """
        应用自定义判决门限并重新判决

        Args:
            tx_bits: 发送比特（用于计算BER）
            rx_signals: 接收信号
            threshold: 判决门限

        Returns:
            判决结果字典

        Raises:
            ValueError: 门限或接收信号包含非有限值、为空或为复数
        """
        # C组修复：验证门限参数，包括复数标量
        if isinstance(threshold, (np.complexfloating, complex)):
            raise ValueError("threshold must be real-valued (complex numbers not supported)")
        if not isinstance(threshold, (int, float, np.number)) or not np.isfinite(threshold):
            raise ValueError("threshold must be a finite number (not NaN or Infinity)")

        # P2-2修复：验证接收信号非空
        rx_array = np.asarray(rx_signals)
        if rx_array.size == 0:
            raise ValueError("rx_signals cannot be empty")

        # P2-5修复：验证接收信号为实数，包括object数组
        if np.iscomplexobj(rx_array) or rx_array.dtype == object:
            raise ValueError("rx_signals must be real-valued (complex numbers not supported)")

        # P2修复：验证接收信号有限性
        if not np.all(np.isfinite(rx_array)):
            raise ValueError("rx_signals must contain only finite values (not NaN or Infinity)")

        # AUD3-01修复：验证发送比特
        tx_array = np.asarray(tx_bits)
        if tx_array.size == 0:
            raise ValueError("tx_bits cannot be empty")

        # AUD4-02修复：拒绝complex dtype（在asarray之后，在isfinite之前）
        if np.iscomplexobj(tx_array):
            raise ValueError("tx_bits must be real-valued (complex dtype not supported)")

        # 验证发送比特不包含非有限值
        if not np.all(np.isfinite(tx_array)):
            raise ValueError("tx_bits must contain only finite values (not NaN or Infinity)")

        # 验证发送比特为0/1
        if not np.all((tx_array == 0) | (tx_array == 1)):
            raise ValueError("tx_bits must contain only 0 or 1")

        rx_bits = self.demodulate_bpsk_with_threshold(rx_array, threshold)
        ber, n_errors = self.calculate_ber_measured(tx_array, rx_bits)

        return {
            'ber': float(ber),
            'n_errors': int(n_errors),
            'threshold': float(threshold)
        }
