FROM osrf/ros:jazzy-desktop-full

SHELL ["/bin/bash", "-c"]

WORKDIR /jazzy_ws

COPY src/ ./src/
COPY fastdds.xml fastdds.xml

# Install dependencies
RUN sudo apt-get update && sudo apt-get install -y \
    ros-jazzy-slam-toolbox ros-jazzy-navigation2 ros-jazzy-nav2-bringup ros-jazzy-pointcloud-to-laserscan \
    python3-pip ffmpeg alsa-utils libasound2-plugins \
    && rm -rf /var/lib/apt/lists/*

RUN sudo apt-get update \
    && rosdep install -i --from-path src --rosdistro jazzy -y \
    && rm -rf /var/lib/apt/lists/*

# Update dependencies
RUN sudo apt-get update && sudo apt-get upgrade -y

# Install Ollama package
RUN python3 -m pip install ollama --break-system-packages

# Install Whisper
RUN pip install -U openai-whisper --break-system-packages

# Build workspace
RUN source /opt/ros/jazzy/setup.bash && colcon build && source /jazzy_ws/install/local_setup.bash

# Set environment variables
ENV FASTRTPS_DEFAULT_PROFILES_FILE=/jazzy_ws/fastdds.xml
ENV LIBGL_ALWAYS_SOFTWARE=1

# Automatically source for each opened terminal
RUN echo "source /opt/ros/jazzy/setup.bash" >> ~/.bashrc \
    && echo "source /jazzy_ws/install/local_setup.bash" >> ~/.bashrc

CMD ["bash"]