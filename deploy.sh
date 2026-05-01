#!/bin/bash

#remove eks image if exists
docker rmi -f dennismuga/tipspesa-ai

#build the image
docker build -t dennismuga/tipspesa-ai .  

#stop container
docker rm -f dennismuga/tipspesa-ai  

#run container
docker run -d --name dennismuga/tipspesa-ai tipspesa-ai

#push to dockerhub (optional)
docker push dennismuga/tipspesa-ai
