#!/usr/bin/env bash
# Prouve que les conteneurs de conversion n'ont AUCUN accès réseau.
# Lance chaque image avec exactement les mêmes options qu'une conversion (lancer_isole),
# puis essaie de sortir. Tout doit échouer.
# Usage : ./verifier-isolement.sh        Code retour : 0 = OK, 1 = ÉCHEC
set -euo pipefail
source "$(cd "$(dirname "$0")" && pwd)/lib.sh"

TEST='
import os, socket
res = {}
res["interfaces"] = sorted(os.listdir("/sys/class/net"))
try:
    socket.create_connection(("1.1.1.1", 443), timeout=3); res["connexion_ip"] = "REUSSIE"
except OSError as e:
    res["connexion_ip"] = "bloquee"
try:
    socket.getaddrinfo("pypi.org", 443); res["dns"] = "REUSSI"
except OSError:
    res["dns"] = "bloque"
for k, v in res.items():
    print(f"  {k:<14}: {v}")
ok = res["interfaces"] == ["lo"] and res["connexion_ip"] == "bloquee" and res["dns"] == "bloque"
raise SystemExit(0 if ok else 1)
'

global=0
for image in "${IMAGE_DOCLING}:actuelle"; do
  echo "== $image"
  if ! image_existe "$image"; then echo "  image absente : lancer ./construire.sh"; global=1; continue; fi
  # Même lancement qu'une conversion, en détaché le temps de lire son mode réseau.
  id=$(docker run -d --network none --read-only --tmpfs /tmp:rw,size=64m --cap-drop ALL \
        --security-opt no-new-privileges --user "$(id -u):$(id -g)" --entrypoint sleep "$image" 30)
  mode=$(docker inspect -f '{{.HostConfig.NetworkMode}}' "$id")
  docker rm -f "$id" >/dev/null
  echo "  mode_reseau   : $mode"
  if lancer_isole --entrypoint python3 "$image" -I -c "$TEST" && [[ "$mode" == "none" ]]; then
    echo "  => OK : aucune sortie possible"
  else
    echo "  => ÉCHEC : ne pas convertir de documents personnels"; global=1
  fi
done
echo
[[ $global -eq 0 ]] && echo "ISOLEMENT OK" || echo "ISOLEMENT EN ÉCHEC"
exit $global
