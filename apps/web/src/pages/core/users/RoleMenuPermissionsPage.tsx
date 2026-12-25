import { useEffect, useState } from 'react'
import { api } from '../../../api/client'
import '../../hospital/billing/hms-master.css'

type Role = { id: string; role_name: string }
type Menu = {
  id: string
  code: string
  label: string
  parent_id: string | null
  sort_order: number
}
type MenuNode = Menu & { children: MenuNode[] }
type Perm = {
  menu_id: string
  can_view: boolean
  can_create: boolean
  can_update: boolean
  can_delete: boolean
}

const PERMISSION_KEYS = ['can_view', 'can_create', 'can_update', 'can_delete'] as const

function buildMenuTree(menus: Menu[]): MenuNode[] {
  const nodes = new Map(menus.map((menu) => [menu.id, { ...menu, children: [] as MenuNode[] }]))
  const roots: MenuNode[] = []
  for (const node of nodes.values()) {
    const parent = node.parent_id ? nodes.get(node.parent_id) : undefined
    if (parent) parent.children.push(node)
    else roots.push(node)
  }
  const sort = (items: MenuNode[]) => {
    items.sort((a, b) => a.sort_order - b.sort_order || a.label.localeCompare(b.label))
    for (const item of items) sort(item.children)
  }
  sort(roots)
  return roots
}

function flattenMenuTree(nodes: MenuNode[], depth = 0): Array<{ menu: Menu; depth: number }> {
  return nodes.flatMap((node) => [
    { menu: node, depth },
    ...flattenMenuTree(node.children, depth + 1),
  ])
}

/**
 * Shared Role Menu Permissions screen for every product.
 * apiBase '' → core /roles + /menus; '/hospital' → Hospital's /hospital API.
 */
export function RoleMenuPermissionsPage({ apiBase = '' }: { apiBase?: string }) {
  const [roles, setRoles] = useState<Role[]>([])
  const [menus, setMenus] = useState<MenuNode[]>([])
  const [roleId, setRoleId] = useState('')
  const [perms, setPerms] = useState<Record<string, Perm>>({})
  const [error, setError] = useState<string | null>(null)
  const [ok, setOk] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    void Promise.all([api.get<Role[]>(`${apiBase}/roles`), api.get<Menu[]>(`${apiBase}/menus`)])
      .then(([r, m]) => {
        setRoles(r)
        setMenus(buildMenuTree(m))
        if (r[0]) setRoleId(r[0].id)
      })
      .catch((e) => setError(e instanceof Error ? e.message : String(e)))
  }, [apiBase])

  useEffect(() => {
    if (!roleId) return
    void api
      .get<Perm[]>(`${apiBase}/roles/${roleId}/permissions`)
      .then((list) => {
        const map: Record<string, Perm> = {}
        const allMenus = flattenMenuTree(menus).map(({ menu }) => menu)
        const menuById = new Map(allMenus.map((menu) => [menu.id, menu]))
        for (const m of allMenus) {
          const existing = list.find((p) => p.menu_id === m.id)
          map[m.id] = existing || {
            menu_id: m.id,
            can_view: false,
            can_create: false,
            can_update: false,
            can_delete: false,
          }
        }
        for (const { menu } of flattenMenuTree(menus)) {
          let parentId = menu.parent_id
          while (parentId) {
            const parent = map[parentId]
            const child = map[menu.id]
            if (parent && child) {
              for (const key of PERMISSION_KEYS) {
                if (child[key]) parent[key] = true
              }
            }
            parentId = menuById.get(parentId)?.parent_id ?? null
          }
        }
        setPerms(map)
      })
      .catch((e) => setError(e instanceof Error ? e.message : String(e)))
  }, [roleId, menus, apiBase])

  function applyCascade(
    current: Record<string, Perm>,
    menuId: string,
    key: (typeof PERMISSION_KEYS)[number],
    checked: boolean,
  ): Record<string, Perm> {
    const next = { ...current }
    const menuRows = flattenMenuTree(menus).map(({ menu }) => menu)
    const nodeById = new Map<string, MenuNode>()
    const indexNodes = (nodes: MenuNode[]) => {
      for (const node of nodes) {
        nodeById.set(node.id, node)
        indexNodes(node.children)
      }
    }
    indexNodes(menus)
    const childrenByParent = new Map<string, Menu[]>()
    for (const menu of menuRows) {
      if (menu.parent_id) {
        const siblings = childrenByParent.get(menu.parent_id) ?? []
        siblings.push(menu)
        childrenByParent.set(menu.parent_id, siblings)
      }
    }
    const apply = (id: string, value: boolean) => {
      const currentPerm = next[id]
      if (currentPerm) next[id] = { ...currentPerm, [key]: value }
    }
    const updateDescendants = (nodes: MenuNode[]) => {
      for (const node of nodes) {
        apply(node.id, checked)
        updateDescendants(node.children)
      }
    }
    const node = nodeById.get(menuId)
    if (!node) return current
    apply(node.id, checked)
    updateDescendants(node.children)

    const updateParents = (child: MenuNode) => {
      if (!child.parent_id) return
      const parent = nodeById.get(child.parent_id)
      if (!parent || !next[parent.id]) return
      const siblingMenus = childrenByParent.get(parent.id) ?? []
      const shouldCheck = checked || siblingMenus.some((sibling) => next[sibling.id]?.[key])
      apply(parent.id, shouldCheck)
      updateParents(parent)
    }
    updateParents(node)
    return next
  }

  function toggle(menuId: string, key: keyof Perm) {
    if (key === 'menu_id' || !PERMISSION_KEYS.includes(key)) return
    setPerms((prev) => applyCascade(prev, menuId, key, !prev[menuId][key]))
  }

  async function save() {
    setBusy(true)
    setError(null)
    setOk(null)
    try {
      await api.put(`${apiBase}/roles/${roleId}/permissions`, {
        permissions: Object.values(perms).filter(
          (p) => p.can_view || p.can_create || p.can_update || p.can_delete,
        ),
      })
      setOk('Permissions saved. User must sign out and sign in again to refresh their menu.')
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="hms-page">
      <h1>Role Menu Permissions</h1>
      {error && <div className="hms-error">{error}</div>}
      {ok && <div className="hms-ok">{ok}</div>}
      <div className="hms-toolbar">
        <label>Role</label>
        <select
          className="hms-field"
          style={{ minWidth: 220 }}
          value={roleId}
          onChange={(e) => setRoleId(e.target.value)}
        >
          {roles.map((r) => (
            <option key={r.id} value={r.id}>
              {r.role_name}
            </option>
          ))}
        </select>
        <button
          className="hms-btn hms-btn-primary"
          type="button"
          disabled={busy || !roleId}
          onClick={() => void save()}
        >
          Save
        </button>
      </div>
      <div className="hms-table-wrap" style={{ maxHeight: 480 }}>
        <table className="hms-table">
          <thead>
            <tr>
              <th>Menu</th>
              <th>View</th>
              <th>Create</th>
              <th>Update</th>
              <th>Delete</th>
            </tr>
          </thead>
          <tbody>
            {flattenMenuTree(menus).map(({ menu: m, depth }) => {
              const p = perms[m.id]
              if (!p) return null
              return (
                <tr key={m.id}>
                  <td>
                    <span style={{ paddingLeft: depth * 20 }}>
                      {m.label} <span style={{ color: '#64748b' }}>({m.code})</span>
                    </span>
                  </td>
                  {PERMISSION_KEYS.map((k) => (
                    <td key={k}>
                      <input
                        type="checkbox"
                        checked={Boolean(p[k])}
                        onChange={() => toggle(m.id, k)}
                      />
                    </td>
                  ))}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}
