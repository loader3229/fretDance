from .hand.LeftHand import LeftHand
from .hand.RightHand import RightHand
from src.midi.midiToNote import calculate_frame
from typing import List
import json


def _merge_left_hand_records(target: dict, source: dict) -> None:
    """将同一帧的两条左手记录合并为一个和弦手型。"""
    merged = [dict(finger) for finger in target["leftHand"]]
    finger_positions = {}
    for i, finger in enumerate(merged):
        if finger["fingerIndex"] != -1:
            finger_positions[finger["fingerIndex"]] = i

    for finger in source["leftHand"]:
        entry = dict(finger)
        finger_index = entry["fingerIndex"]
        if finger_index == -1:
            # 空弦音符没有手指编号，不同空弦需要全部保留
            if not any(
                existing["fingerIndex"] == -1
                and existing["fingerInfo"] == entry["fingerInfo"]
                for existing in merged
            ):
                merged.append(entry)
            continue

        press = entry["fingerInfo"].get("press", 0)
        if finger_index not in finger_positions:
            finger_positions[finger_index] = len(merged)
            merged.append(entry)
        else:
            existing_pos = finger_positions[finger_index]
            existing_press = merged[existing_pos]["fingerInfo"].get("press", 0)
            # 已按弦的手指优先保留；若都处于按弦状态则采用更晚的记录
            if 0 < press < 5 or not (0 < existing_press < 5):
                merged[existing_pos] = entry

    target["leftHand"] = merged
    target["use_barre"] = source["use_barre"]
    target["hand_position"] = source["hand_position"]
    target["real_tick"] = source["real_tick"]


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

        # 低 FPS 下不同音符可能落在同一帧，将它们合并成同一帧的和弦手型
        merged_hands = []
        merged_count = 0
        for item in handsDict:
            if merged_hands and merged_hands[-1]["frame"] == item["frame"]:
                _merge_left_hand_records(merged_hands[-1], item)
                merged_count += 1
            else:
                merged_hands.append(item)
        handsDict = merged_hands

        print(
            f"同帧音符合并统计: 共 {len(handsDict)} 条记录，合并同帧记录 {merged_count} 条")

        with open(jsonFilePath, 'w', encoding='utf-8') as f:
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

        with open(jsonFilePath, 'w', encoding='utf-8') as f:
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
