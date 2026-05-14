#!/usr/bin/env python3

import sys
import time

import rclpy
from rclpy.node import Node


IMPORTANT_TOPICS = [
    '/odom',
    '/rtabmap/info',
    '/rtabmap/mapData',
    '/rtabmap/cloud_map',
    '/rtabmap/grid_map',
    '/tf',
    '/tf_static',
]

FALLBACK_TOPICS = [
    '/rtabmap/odom',
]


class RtabmapTopicChecker(Node):
    def __init__(self):
        super().__init__('check_rtabmap_topics')

    def get_topics(self):
        topic_pairs = self.get_topic_names_and_types()
        return {name: types for name, types in topic_pairs}


def print_topic_status(topics):
    print('')
    print('========== RTAB-Map Topic Check ==========')

    for topic in IMPORTANT_TOPICS:
        if topic in topics:
            print(f'[OK]   {topic}')
            for topic_type in topics[topic]:
                print(f'       - {topic_type}')
        else:
            print(f'[MISS] {topic}')

    print('')
    print('---------- Fallback / extra check ----------')
    for topic in FALLBACK_TOPICS:
        if topic in topics:
            print(f'[OK]   {topic}')
            for topic_type in topics[topic]:
                print(f'       - {topic_type}')
        else:
            print(f'[MISS] {topic}')

    print('')
    print('---------- Warnings ----------')

    odom_ok = '/odom' in topics or '/rtabmap/odom' in topics
    info_ok = '/rtabmap/info' in topics

    if not odom_ok:
        print('[WARN] Chưa thấy /odom hoặc /rtabmap/odom.')
        print('       Kiểm tra stereo_odometry log, TF base_link -> camera frame,')
        print('       và left/right image_rect + camera_info có đang publish không.')

    if not info_ok:
        print('[WARN] Chưa thấy /rtabmap/info.')
        print('       RTAB-Map có thể chưa chạy, chưa nhận input, hoặc namespace khác.')

    if odom_ok and info_ok:
        print('[OK] Có odometry topic và /rtabmap/info. Giai đoạn 8 có tín hiệu tốt.')

    print('==========================================')
    print('')


def main():
    rclpy.init(args=sys.argv)
    node = RtabmapTopicChecker()

    try:
        # Let discovery settle a little.
        for _ in range(10):
            rclpy.spin_once(node, timeout_sec=0.1)
            time.sleep(0.05)

        topics = node.get_topics()
        print_topic_status(topics)

    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
