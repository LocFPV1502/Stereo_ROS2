# ============================================================
# Stereo_ROS2 Docker Image
#   ROS 2 Humble + RTAB-Map stereo SLAM + IMU + Open3D
#   Target: x86_64 (Ubuntu 22.04 native / WSL2)
# ============================================================

FROM osrf/ros:humble-desktop-full

ENV DEBIAN_FRONTEND=noninteractive
ENV LANG=C.UTF-8
ENV LC_ALL=C.UTF-8

# ---- Non-root user (create early so UID/GID is stable) ----
ARG USERNAME=ros
ARG USER_UID=1000
ARG USER_GID=1000
RUN groupadd --gid $USER_GID $USERNAME \
    && useradd --uid $USER_UID --gid $USER_GID -m $USERNAME \
    && usermod -aG video,dialout $USERNAME \
    && echo "$USERNAME ALL=(ALL) NOPASSWD:ALL" >> /etc/sudoers

# ---- System dependencies ----
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3-yaml \
    python3-opencv \
    python3-numpy \
    python3-serial \
    python3-pip \
    python3-venv \
    ros-humble-rtabmap-ros \
    ros-humble-rtabmap-launch \
    ros-humble-imu-filter-madgwick \
    tmux \
    v4l-utils \
    usbutils \
    && rm -rf /var/lib/apt/lists/*

# ---- Open3D for post-processing ----
# Pin numpy<2 to keep compatibility with ROS 2 Humble (compiled against numpy 1.x)
RUN pip3 install --no-cache-dir "numpy<2" PyYAML open3d

# ---- Workspace setup ----
ENV ROS_WS=/home/${USERNAME}/stereo_ros2_ws
ENV PROJECT_DIR=/home/${USERNAME}/Stereo_ROS2

# Copy source and scripts as root, then chown
COPY stereo_ros2_ws/src ${ROS_WS}/src
COPY scripts ${PROJECT_DIR}/scripts

RUN chown -R ${USERNAME}:${USERNAME} ${ROS_WS} ${PROJECT_DIR}

# Build workspace AS the ros user (so build/install/log are owned by ros)
USER ${USERNAME}
WORKDIR ${ROS_WS}

RUN /bin/bash -c "source /opt/ros/humble/setup.bash \
    && colcon build --symlink-install --packages-select stereo_camera_pkg imu_mpu6050_pkg" \
    && echo "source /opt/ros/humble/setup.bash" >> /home/${USERNAME}/.bashrc \
    && echo "source ${ROS_WS}/install/setup.bash" >> /home/${USERNAME}/.bashrc

# ---- Output directories ----
USER root
RUN mkdir -p ${PROJECT_DIR}/exports/{raw_clouds,clean_clouds,meshes} \
    ${PROJECT_DIR}/reports \
    ${PROJECT_DIR}/runtime_logs \
    && chown -R ${USERNAME}:${USERNAME} ${PROJECT_DIR}

# ---- Entrypoint ----
COPY docker-entrypoint.sh /docker-entrypoint.sh
RUN chmod +x /docker-entrypoint.sh

# ---- Environment ----
ENV DISPLAY=${DISPLAY:-:0}
ENV QT_X11_NO_MITSHM=1
ENV NVIDIA_VISIBLE_DEVICES=all
ENV NVIDIA_DRIVER_CAPABILITIES=all

USER ${USERNAME}
WORKDIR ${PROJECT_DIR}

ENTRYPOINT ["/docker-entrypoint.sh"]
CMD ["help"]
