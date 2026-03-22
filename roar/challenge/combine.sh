#!/bin/bash

head -n 13 lion.txt > flag.txt
cat flag_escaped.txt >> flag.txt
tail -n 13 lion.txt >> flag.txt
