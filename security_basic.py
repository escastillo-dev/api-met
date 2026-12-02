# security_basic.py
from typing import List, Optional, Dict, Any, Set
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from DAO.UsuariosDAO import get_usuario_by_id, check_password, get_sucursales_de_usuario

security = HTTPBasic()

# NOTA: Ya no se restringe por nivel de usuario a nivel de API.
# El control de permisos por nivel/rol se maneja en el front-end.
# Se deja ADMIN_LEVELS solo por compatibilidad, pero no se usa para bloquear.
ADMIN_LEVELS: Set[int] = {1, 2, 3, 4, 6}  # ejemplo: 1=Admin, 2=Coordinador, 3=Supervisor

def require_roles(allowed_levels: Optional[Set[int]] = None):
    """
    Devuelve una dependencia que valida BasicAuth (usuario/password/estatus activo).
    El parámetro `allowed_levels` se conserva por compatibilidad con las llamadas
    existentes, pero YA NO se usa para restringir el acceso por nivel de usuario.
    """

    async def _dep(credentials: HTTPBasicCredentials = Depends(security)) -> Dict[str, Any]:
        # username debe ser el idUsuarios (int) según tu modelo
        try:
            user_id = int(credentials.username)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Usuario inválido")

        user = get_usuario_by_id(user_id)
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Usuario no encontrado")

        if int(user["Estatus"]) != 1:
            raise HTTPException(status_code=403, detail="Usuario inactivo")

        if not check_password(credentials.password, user["Contraseña"]):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Credenciales inválidas")

        nivel = int(user["idNivelUsuario"])
        # Ya NO se valida `nivel not in allowed_levels` — el front controla permisos.

        # Devuelve el usuario autenticado para usarlo en el endpoint
        return {
            "IdUsuarios": user["IdUsuarios"],
            "NombreUsuario": user["NombreUsuario"],
            "idNivelUsuario": nivel,
            "Estatus": user["Estatus"],
        }

    return _dep


def parse_sucursales_csv(sucursales: Optional[str]) -> List[str]:
    """
    Convierte un CSV de idCentro (ej. 'C001, C002,,C001') en una lista
    limpia: recorta espacios, descarta vacíos y elimina duplicados
    preservando el orden de aparición.
    """
    if not sucursales:
        return []
    vistos: Set[str] = set()
    limpio: List[str] = []
    for parte in sucursales.split(","):
        valor = parte.strip()
        if valor and valor not in vistos:
            vistos.add(valor)
            limpio.append(valor)
    return limpio


def resolve_centros_permitidos(
    id_usuarios: int,
    id_centro: Optional[str] = None,
    sucursales: Optional[str] = None,
) -> List[str]:
    """
    Calcula la lista final de idCentro que el usuario autenticado puede
    consultar en un endpoint filtrable por sucursal, SIEMPRE intersectada
    contra las sucursales realmente asignadas al usuario (met_usuariosuc),
    sin confiar únicamente en lo que envíe el cliente.

    Reglas de prioridad:
      1. `id_centro` (una sola sucursal) tiene prioridad. Debe pertenecer a
         las sucursales asignadas al usuario; si no, se rechaza con 403.
      2. `sucursales` (CSV de idCentro) se limpia (trim/sin vacíos/sin
         duplicados) y se intersecta con las sucursales asignadas.
      3. Si no viene ninguno de los dos, se usan todas las sucursales
         asignadas al usuario (no todo lo registrado en el sistema).

    Si el usuario no tiene sucursales asignadas, siempre se devuelve una
    lista vacía, para que los DAO respondan con datos vacíos/ceros en vez
    de con todo.
    """
    asignadas = {row["idCentro"] for row in get_sucursales_de_usuario(id_usuarios)}

    if id_centro:
        if id_centro not in asignadas:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No tiene acceso a la sucursal indicada",
            )
        return [id_centro]

    solicitadas = parse_sucursales_csv(sucursales)
    if solicitadas:
        return [c for c in solicitadas if c in asignadas]

    return sorted(asignadas)
