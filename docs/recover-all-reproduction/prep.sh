set -eu
mkdir kubobase
docker run --name recover30-seedk --rm --cpus=2 --memory=768m --memory-swap=768m --network none --user "$(id -u)" -v "$PWD/data:/fixture:ro" -v "$PWD/kubobase:/lab" -e IPFS_PATH=/lab --entrypoint sh c11759f51eca -ec '
ipfs init --empty-repo --profile pebbleds,autoconf-off,announce-off >/dev/null
ipfs config --json Discovery.MDNS.Enabled false
ipfs dag import --pin-roots=false --silent /fixture/missing.car
ipfs dag import --silent /fixture/fixed*.car
ipfs pin ls --type=recursive --quiet --stream | wc -l' > seedk.log 2>&1 &
k=$!
docker run --name recover30-seedc --rm --cpus=1.5 --memory=768m --memory-swap=768m --network none --user "$(id -u)" -v "$PWD/seed":/lab -v "$PWD/data:/fixture:ro" --entrypoint ipfs-cluster-service a83266c524f1 -c /lab state import -f /fixture/state.ndjson >seedc.log 2>&1 &
c=$!
wait "$k" && echo kubo-ready || echo kubo-error
wait "$c" && echo cluster-ready || echo cluster-error
du -sh seed kubobase
