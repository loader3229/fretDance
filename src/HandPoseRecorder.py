from .hand.LeftHand import LeftHand
from .hand.RightHand import RightHand
from src.midi.midiToNote import calculate_frame
from typing import List
import json


class HandPoseRecorder():
    """
    a recorder for hand pose. 一个手势记录器，用于记录左手指法
    """

    def __init__(self) -> None:
        self.handPoseList = []
        self.currentEntropy = 0.0
        self.entropys = []
        self.real_ticks = []

    def addHandPose(self, handPose: LeftHand, entropy: float, real_tick: float) -> None:
        self.handPoseList.append(handPose)
        self.currentEntropy += entropy
        self.entropys.append(self.currentEntropy)
        self.real_ticks.append(real_tick)

    def currentHandPose(self) -> LeftHand:
        return self.handPoseList[-1]

    def outputCurrent(self, showOpenFinger: bool = False) -> None:
        if len(self.handPoseList) > 0:
            print("Entropy: ", self.currentEntropy)
            print("real_tick: ", self.real_ticks[-1])
            self.handPoseList[-1].output(showOpenFinger)

    def output(self, showOpenFinger: bool = False) -> None:
        for i in range(1, len(self.handPoseList)):
            print("Entropy: ", self.entropys[i])
            print("real_tick: ", self.real_ticks[i])
            self.handPoseList[i].output(showOpenFinger)

    def save(self, jsonFilePath: str, tempo_changes: List[tuple], ticks_per_beat: int, FPS: int):

        handsDict = []
        for i in range(1, len(self.handPoseList)):
            handInfo = []
            real_tick = self.real_ticks[i]
            frame = calculate_frame(
                tempo_changes, ticks_per_beat, FPS, real_tick)
            leftHand = self.handPoseList[i]
            for finger in leftHand.fingers:
                fingerIndex = finger._fingerIndex
                fingerInfo = {
                    "stringIndex": finger.stringIndex,
                    "stringIndices": finger.stringIndices,
                    "fret": finger.fret,
                    "press": finger.press
                }
                handInfo.append({
                    "fingerIndex": fingerIndex,
                    "fingerInfo": fingerInfo
                })

            handsDict.append({
                "real_tick": real_tick,
                "frame": frame,
                "leftHand": handInfo,
                "use_barre": leftHand.useBarre,
                "hand_position": leftHand.handPosition
            })

        # 按 frame 稳定排序，保留同一帧内记录的原始先后顺序
        handsDict.sort(key=lambda x: x["frame"])

        # 同一帧可能对应多个音符（低 FPS 或多轨），不能丢弃；
        # 将重复帧的后续记录顺延到下一个可用帧，保证帧号严格递增且所有音符都保留。
        adjusted_count = 0
        last_frame = None
        for item in handsDict:
            if last_frame is not None and item["frame"] <= last_frame:
                item["frame"] = last_frame + 1
                adjusted_count += 1
            last_frame = item["frame"]

        print(
            f"帧调整统计: 共 {len(handsDict)} 条记录，顺延重复帧 {adjusted_count} 条")

        with open(jsonFilePath, 'w') as f:
            json.dump(handsDict, f, indent=4)


class RightHandRecorder():
    def __init__(self) -> None:
        self.handPoseList = []
        self.currentEntropy = 0
        self.entropys = []
        self.real_ticks = []

    def addHandPose(self, handPose: RightHand, entropy: int, real_tick: float) -> None:
        self.handPoseList.append(handPose)
        self.currentEntropy += entropy
        self.entropys.append(self.currentEntropy)
        self.real_ticks.append(real_tick)

    def currentHandPose(self) -> RightHand:
        return self.handPoseList[-1]

    def save(self, jsonFilePath: str, tempo_changes: List[tuple], ticks_per_beat: int, FPS: int):
        handsDict = []
        for i in range(1, len(self.handPoseList)):
            handInfo = []
            real_tick = self.real_ticks[i]
            frame = calculate_frame(
                tempo_changes, ticks_per_beat, FPS, real_tick)
            rightHand = self.handPoseList[i]
            handInfo = {
                "usedFingers": rightHand.usedFingers,
                "rightFingerPositions": rightHand.rightFingerPositions,
            }

            handsDict.append({
                "real_tick": real_tick,
                "frame": frame,
                "rightHand": handInfo
            })

        with open(jsonFilePath, 'w') as f:
            json.dump(handsDict, f, indent=4)

    def output(self):
        print("Entropy: ", self.currentEntropy)
        for i in range(1, len(self.handPoseList)):
            print("Entropy: ", self.entropys[i])
            print("real_tick: ", self.real_ticks[i])
            self.handPoseList[i].output()


class HandPoseRecordPool():
    """
    a pool including hand pose recorders. 包含手势记录器的池子
    :param size: size of the pool. 池子的大小
    """

    def __init__(self, size: int = 10) -> None:
        self.curHandPoseRecordPool = []
        self.preHandPoseRecordPool = []
        self.size = size

    def readyForRecord(self) -> None:
        self.preHandPoseRecordPool = self.curHandPoseRecordPool[:]
        self.curHandPoseRecordPool = []

    def check_insert_index(self, entropy: float) -> int:
        current_size = len(self.curHandPoseRecordPool)
        current_HandPoseRecord_is_largest = current_size > 0 and entropy >= self.curHandPoseRecordPool[
            -1].currentEntropy
        if current_size == self.size and current_HandPoseRecord_is_largest:
            return -1

        if current_size == 0 or (current_size < self.size and current_HandPoseRecord_is_largest):
            return current_size

        for i in range(current_size):
            if entropy < self.curHandPoseRecordPool[i].currentEntropy:
                return i

        return current_size

    def insert_new_hand_pose_recorder(self, newHandPoseRecorder, index):
        # 插入新的元素
        self.curHandPoseRecordPool.insert(index, newHandPoseRecorder)

        # 如果插入后的大小超过了 self.size，移除最后一个元素
        if len(self.curHandPoseRecordPool) > self.size:
            self.curHandPoseRecordPool.pop()
