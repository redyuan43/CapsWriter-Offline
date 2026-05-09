#!/usr/bin/env bash
SPARK_HOST="${SPARK_HOST:-100.101.224.24}"
export NO_PROXY="${NO_PROXY:+$NO_PROXY,}${SPARK_HOST},spark-31d6.taild500c8.ts.net"
export no_proxy="${no_proxy:+$no_proxy,}${SPARK_HOST},spark-31d6.taild500c8.ts.net"
AGX_ASR_URL="http://${SPARK_HOST}:8001" AGX_TTS_URL="http://${SPARK_HOST}:8002" ./start.sh
