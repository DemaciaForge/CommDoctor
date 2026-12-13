#!/usr/bin/env python3
"""创建P2-F01空数组检查的反事实变异"""
import sys
sys.dont_write_bytecode = True

with open('bpsk_simulator.py', 'r', encoding='utf-8') as f:
    original = f.read()

# 移除三个空数组检查
mutated = original.replace(
    '''        # P2-F01修复：拒绝空数组
        if rx_signal.size == 0:
            raise ValueError("received signal cannot be empty")''',
    '        # MUTATION: Empty check removed for counterfactual test'
)

mutated = mutated.replace(
    '''        # P2-F01修复：拒绝空数组
        if symbols_array.size == 0:
            raise ValueError("symbols cannot be empty")''',
    '        # MUTATION: Empty check removed for counterfactual test'
)

mutated = mutated.replace(
    '''        # P2-F01修复：拒绝空数组
        if sig_array.size == 0:
            raise ValueError("signals cannot be empty")''',
    '        # MUTATION: Empty check removed for counterfactual test\n        pass  # Empty check removed'
)

# 验证所有替换成功
count = mutated.count('MUTATION: Empty check removed')
if count != 3:
    print(f'警告：只替换了 {count} 处')
    sys.exit(1)
else:
    print(f'成功创建 {count} 处变异')

with open('bpsk_simulator_mutated.py', 'w', encoding='utf-8') as f:
    f.write(mutated)
