#!/bin/bash

cp feeds.conf.default feeds.conf
echo "src-git node https://github.com/nxhack/openwrt-node-packages.git;openwrt-19.07" >> feeds.conf
echo "src-git openlumi https://github.com/openlumi/openwrt-lumi-packages.git;22.03" >> feeds.conf

