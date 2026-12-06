"""Acesso às APIs públicas do Roblox (sem login).

Fluxo:
  nick -> userId  (users.roblox.com)
  userId -> descritor 3D (thumbnails.roblox.com/v1/users/avatar-3d)
  descritor -> obj / mtl / texturas (CDN rbxcdn.com)
"""
import json
import ssl
import time
import urllib.request
import urllib.error

UA = "Mozilla/5.0 (imporblox/1.0)"


class RobloxError(Exception):
    pass


def _ssl_context():
    # No Android e em alguns PCs o Python não acha os certificados: usa o certifi.
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


_CTX = _ssl_context()


def _request(url, data=None, timeout=30):
    headers = {"User-Agent": UA, "Accept": "application/json, */*"}
    body = None
    if data is not None:
        body = json.dumps(data).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout, context=_CTX) as r:
        return r.read()


def get_json(url, data=None):
    return json.loads(_request(url, data).decode("utf-8"))


def resolve_user(query):
    """Aceita nick ou número de user. Retorna (user_id, nome)."""
    q = str(query).strip().lstrip("@")
    if not q:
        raise RobloxError("Digite um nick ou um número de user.")
    if q.isdigit():
        uid = int(q)
        try:
            info = get_json(f"https://users.roblox.com/v1/users/{uid}")
            return uid, info.get("name") or str(uid)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise RobloxError(f"Não existe usuário com o número {uid}.")
            raise
    res = get_json("https://users.roblox.com/v1/usernames/users",
                   {"usernames": [q], "excludeBannedUsers": False})
    data = res.get("data") or []
    if not data:
        raise RobloxError(f"Nick '{q}' não encontrado.")
    return int(data[0]["id"]), data[0].get("name") or q


def lookup(query):
    """Dados para a pré-visualização: id, nick, nome de exibição e foto (PNG bytes)."""
    uid, name = resolve_user(query)
    info = {"id": uid, "name": name, "displayName": name, "image": None}
    try:
        u = get_json(f"https://users.roblox.com/v1/users/{uid}")
        info["name"] = u.get("name") or name
        info["displayName"] = u.get("displayName") or info["name"]
    except Exception:
        pass
    try:
        t = get_json("https://thumbnails.roblox.com/v1/users/avatar"
                     f"?userIds={uid}&size=420x420&format=Png&isCircular=false")
        url = (t.get("data") or [{}])[0].get("imageUrl")
        if url:
            info["image"] = _request(url)
    except Exception:
        pass
    return info


def cdn_candidates(hash_):
    """Possíveis URLs do CDN para um hash (o Roblox já mudou isso algumas vezes)."""
    if hash_.startswith("http"):
        return [hash_]
    urls = []
    for n in (len(hash_), 38, 32):
        i = 31
        for ch in hash_[:n]:
            i ^= ord(ch)
        u = f"https://t{i % 8}.rbxcdn.com/{hash_}"
        if u not in urls:
            urls.append(u)
    urls.append(f"https://tr.rbxcdn.com/{hash_}")
    urls += [f"https://t{k}.rbxcdn.com/{hash_}" for k in range(8)]
    seen, out = set(), []
    for u in urls:
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


def cdn_get(hash_):
    last = None
    for url in cdn_candidates(hash_):
        try:
            return _request(url)
        except Exception as e:  # tenta o próximo servidor
            last = e
    raise RobloxError(f"Falha ao baixar {hash_[:20]}... do CDN ({last}).")


def get_avatar_3d(user_id, progress=None, tries=12):
    """Retorna dict com: obj(bytes), mtl(bytes), textures{hash: bytes}, meta(dict)."""
    url = f"https://thumbnails.roblox.com/v1/users/avatar-3d?userId={user_id}"
    info = None
    for k in range(tries):
        info = get_json(url)
        if info.get("state") == "Completed" and info.get("imageUrl"):
            break
        if progress:
            progress(f"Roblox gerando o modelo 3D... ({info.get('state')})")
        time.sleep(2.5)
    else:
        raise RobloxError(f"O Roblox não liberou o modelo 3D (estado: {info.get('state')}). "
                          "Tente de novo em alguns segundos.")
    meta = get_json(info["imageUrl"])
    if progress:
        progress("Baixando malha (OBJ)...")
    obj = cdn_get(meta["obj"])
    mtl = cdn_get(meta["mtl"])
    textures = {}
    for i, h in enumerate(meta.get("textures") or []):
        if progress:
            progress(f"Baixando textura {i + 1}/{len(meta['textures'])}...")
        textures[h] = cdn_get(h)
    return {"obj": obj, "mtl": mtl, "textures": textures, "meta": meta}
