"""兼容旧入口：核心实现已合并到 FretDancer.py。"""
from FretDancer import *  # noqa: F401,F403
from FretDancer import (
    generateLeftHandRecorder,
    generateRightHandRecorder,
    leftHand2ElectronicRightHand,
    main,
    update_recorder_pool,
    update_right_hand_recorder_pool,
)
from src.utils.paths import midi_path

# 旧版拼写兼容
generateLeftHandRecoder = generateLeftHandRecorder
generateRightHandRecoder = generateRightHandRecorder


if __name__ == "__main__":
    main("asuka", str(midi_path("Sunburst")), [1], -1, 30,
         ["d", "b", "G", "D", "A", "D1"], False, 0)
