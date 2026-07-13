#!/bin/bash

#stop container
docker stop linux-lab-ai  

#remove container
docker rm linux-lab-ai  

#remove eks image if exists
docker rmi -f dennismuga/tipspesa-ai

#run container
docker run -d --env-file .env --name ubuntu-lab-ai dennismuga/tipspesa-ai 
