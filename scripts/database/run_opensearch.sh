#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
source ./scripts/dev/launch_env.sh
load_launch_env opensearch
mkdir -p .runtime
cd .runtime
umask 022
dist=opensearch-2.19.3
if [[ ! -x $dist/bin/opensearch ]]; then
  archive=$dist-linux-x64.tar.gz
  curl --retry 5 -fL -C - "https://artifacts.opensearch.org/releases/bundle/opensearch/2.19.3/$archive" -o "$archive"
  echo "13c1df3bf6e8a46bff1e43d6ac664b82c3e839283b9a10c9fd549d1b44f9f039e24de91f51063d7d0a9945d6d6136e9d8a47588a7d9867405501274d4c943df3  $archive" | sha512sum -c -
  tar xzf "$archive"
fi
cd "$dist"
mkdir -p ../unused-plugins
for dir in plugins/*; do
  case "$dir" in plugins/opensearch-knn|plugins/opensearch-job-scheduler) continue;; esac
  mv "$dir" ../unused-plugins/
done
cat >config/opensearch.yml <<YML
cluster.name: mem0-demo
network.host: 127.0.0.1
http.port: $OPENSEARCH_PORT
transport.port: $OPENSEARCH_TRANSPORT_PORT
discovery.type: single-node
node.store.allow_mmap: false
YML
export LD_LIBRARY_PATH="$PWD/plugins/opensearch-knn/lib"
export OPENSEARCH_JAVA_OPTS="-Xms512m -Xmx512m -XX:ActiveProcessorCount=3"
if (( EUID == 0 )); then
  chown -R nobody:nogroup .
  exec runuser -u nobody -- env LD_LIBRARY_PATH="$LD_LIBRARY_PATH" OPENSEARCH_JAVA_OPTS="$OPENSEARCH_JAVA_OPTS" "$PWD/bin/opensearch"
fi
exec "$PWD/bin/opensearch"
