#!/bin/bash
# Dead-man switch: power off after 48 h. Instances are launched with
# InstanceInitiatedShutdownBehavior=terminate, so power-off terminates them.
shutdown -h +2880 "trace-flight testbed auto-terminate"
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y build-essential autoconf automake libtool pkg-config git cmake \
  libev-dev libjemalloc-dev python3 python3-pip iproute2 ethtool jq \
  linux-modules-extra-aws || true
modprobe sch_netem || true
modprobe ifb numifbs=1 || true
touch /var/tmp/trace-flight-userdata-done
