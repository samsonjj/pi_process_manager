#!/bin/bash
# Simple counter script for testing the process manager

counter=0
while true; do
    echo "Counter: $counter"
    counter=$((counter + 1))
    sleep 2
done
