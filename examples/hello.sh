#!/bin/bash
# Simple hello world script for testing

echo "Hello from Pi Process Manager!"
echo "Script started at: $(date)"

for i in {1..10}; do
    echo "Iteration $i of 10"
    sleep 3
done

echo "Script completed at: $(date)"
