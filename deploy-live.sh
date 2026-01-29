#!/bin/bash

#remove image if exists
#docker rmi -f tipspesa-live

#build the image
docker build -t dennismuga/tipspesa-live:latest . 

#stop container
#docker rm -f tipspesa-live  

#run container
#docker run -d --name tipspesa-live tipspesa-live

#push to dockerhub (optional)
docker push dennismuga/tipspesa-live:latest




