# Vision Language Model Navigation (Isaac Sim)

This project involves navigating a robot in an Isaac Sim simulation using natural language, with the aid of a Vision Language Model (VLM). There are 3 parts to this setup: Isaac Sim, ROS2 Jazzy and Ollama, which run in separate Docker containers.

## Prerequisites
- Docker installation ([Install Docker Engine](https://docs.docker.com/engine/install/))

## Isaac Sim Docker Setup
Follow the [Isaac Sim Documentation - Container Installation](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/install_container.html) to create the Isaac Sim Docker container.

The Universal Scene Description (USD) file, warehouse.usd, should be copied to the Docker container. It contains a warehouse scene with the Jackal robot, as well as various Omniverse ActionGraphs used for differential drive, publishing transfrom trees and sending camera and LiDAR data. 

```
git clone https://github.com/GREYHAT262/jazzy_ws.git
cd jazzy_ws
docker cp warehouse.usd isaac-sim:/isaac-sim/warehouse.usd
```

## ROS2 Jazzy Docker Setup
Create the Docker container for ROS2 Jazzy. 

```
cd jazzy_ws
docker build -t vlm_sim:jazzy .

docker run -it \
    --net=host \
    --privileged \
    --env="DISPLAY" \
    --env="ROS_DOMAIN_ID" \
    --env="QT_X11_NO_MITSHM=1" \
    --device /dev/snd \
    --group-add audio \
    -v /tmp/.X11-unix:/tmp/.X11-unix \
    --name vlm_simulation \
    vlm_sim:jazzy \
    /bin/bash
```

## Ollama Docker Setup
Create the Docker container for Ollama. Qwen3.5 is the VLM used. 

```
docker run -d \
    --gpus=all 
    -e OLLAMA_HOST=0.0.0.0 
    -v ollama:/root/.ollama 
    -p 11434:11434 
    --name ollama 
    ollama/ollama

docker exec -it ollama ollama run qwen3.5
```

## Getting Started

Start all the Docker containers and enable GUI to be displayed.
```
docker start isaac-sim
docker start vlm_simulation
docker start ollama

xhost +
```

Inside the Isaac Sim container, run the app and open warehouse.usd, then click the play button to start the simulation.
```
docker exec -it isaac-sim bash
./runapp.sh
```

Inside the ROS2 container, run this command to run the script.
```
docker exec -it vlm_simulation bash
ros2 run vlm_navigation controller
```

The following output and prompt should appear, and rviz2 should pop up to show the LiDAR scans and costmap. 
```
Starting SLAM and Navigation stack...
Choose 'text' (t), 'voice' (v), 'image' (i) or 'quit' (q):
```

Different prompts appear depending on the input mode chosen.
```
[TEXT] Enter instruction (or 'q' to exit and 's' to change input mode): 

[VOICE] Press ENTER to start recording (or 'q' to exit and 's' to change input mode): 

[IMAGE] Enter image path (or 'q' to exit and 's' to change input mode): 
``` 

Subsequently, the process can be terminated at any time by typing `c` followed by the `Enter` key.

```
ROBOT BUSY | Type 'c' and press ENTER to cancel current process.
```