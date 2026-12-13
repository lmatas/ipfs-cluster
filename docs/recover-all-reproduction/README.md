# RecoverAll queue saturation reproduction

The measured baseline is IPFS Cluster 1.1.6 at 2182e887ef378f906455784396f1011df968822c. Both runs used Linux ARM64, Go 1.26.3 for Cluster, and synthetic raw blocks already present in Kubo. Queue capacity was 300, concurrency 8 and the recovery interval 9 seconds. Both runs saturated the queue on every sweep.

From a fresh disposable directory, copy the four scripts here. The harness requires an ARM64 Docker host with the original Cluster image a83266c524f1 and Kubo 0.44.0-dev image c11759f51eca, plus Python 3. Build the patched service using Go 1.26.3 and CGO_ENABLED=0, then place it at build-bin/ipfs-cluster-service relative to that directory. Run:

```sh
mkdir seed
docker run --rm --network none --user "$(id -u)" -v "$PWD/seed":/lab --entrypoint ipfs-cluster-service a83266c524f1 -c /lab init
python3 prepare.py
bash prep.sh
python3 -u thirty.py base30 off > base30.jsonl
python3 -u thirty.py fix30 off > fix30.jsonl
python3 summarize-thirty.py
```

The harness starts fresh copies of the same fixture in internal Docker networks and verifies the final pins directly in Kubo. The summary asserts 30 queue saturations on each run, 60 retained goroutines after GC on the baseline, and zero after each sweep and after GC on the patched run. CID/min during active pinning fell 1.47% and CID/min across full recovery intervals fell 0.06%. Peak RSS fell from 368.1 MiB to 95.3 MiB. See [measurements](results.json).

The existing tests for pintracker/stateless and state/dsstate passed on the patched code. The rates characterize local pinning in the lab.
