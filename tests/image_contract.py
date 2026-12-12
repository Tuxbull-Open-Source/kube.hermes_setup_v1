"""Read the public pinned OCI index and amd64 config; never uses Docker credentials."""

import hashlib
import json
from urllib.request import Request, urlopen

INDEX = "sha256:08cb9e4a747055943ab6e7d9c3940c1a622cd032e7bf2f0c63cf9afcb080158a"
BASE = "https://registry-1.docker.io/v2/nousresearch/hermes-agent/"


def main():
    with urlopen(
        "https://auth.docker.io/token?service=registry.docker.io&scope=repository:nousresearch/hermes-agent:pull",
        timeout=20,
    ) as res:
        token = json.load(res)["token"]

    def get(path, digest):
        req = Request(
            BASE + path,
            headers={
                "Authorization": "Bearer " + token,
                "Accept": "application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json",
            },
        )
        with urlopen(req, timeout=30) as res:
            raw = res.read()
        assert "sha256:" + hashlib.sha256(raw).hexdigest() == digest
        return json.loads(raw)

    index = get("manifests/v1.0.2", INDEX)
    child = next(
        x["digest"]
        for x in index["manifests"]
        if x["platform"] == {"os": "linux", "architecture": "amd64"}
    )
    cfg = get("manifests/" + child, child)["config"]["digest"]
    meta = get("blobs/" + cfg, cfg)["config"]
    assert meta["Entrypoint"] == ["/opt/hermes/docker/entrypoint-dispatch.sh"]
    assert "HERMES_HOME=/opt/data" in meta["Env"]
    print("Verified v1.0.2 index, amd64 manifest and image config:", INDEX, child, cfg)


if __name__ == "__main__":
    main()
