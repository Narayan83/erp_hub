import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, ApiError } from '../api/client'

type Product = {
  id: string
  code: string
  name: string
  hsn_code: string | null
  rate: number
  gst_percent: number
  sort_order: number
  is_active: boolean
}

type SelectedItem = {
  product: Product
  qty: number
}

type ProductSelectorProps = {
  value?: SelectedItem[]
  onChange?: (items: SelectedItem[]) => void
  collapsedByDefault?: boolean
  label?: string
}

export function ProductSelector({
  value: initialValue = [],
  onChange,
  collapsedByDefault = true,
  label = 'Products',
}: ProductSelectorProps) {
  const [products, setProducts] = useState<Product[]>([])
  const [search, setSearch] = useState('')
  const [collapsed, setCollapsed] = useState(collapsedByDefault)
  const [selected, setSelected] = useState<SelectedItem[]>(initialValue)
  const [error, setError] = useState('')
  const [addQty, setAddQty] = useState(1)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    setSelected(initialValue)
  }, [initialValue])

  const load = async () => {
    setError('')
    try {
      const rows = await api.get<Product[]>('/lodge/products')
      setRows(rows)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load products')
    }
  }

  const setRows = (rows: Product[]) => {
    setProducts(rows.filter((p) => p.is_active))
  }

  useEffect(() => {
    void load()
  }, [])

  const visible = useMemo(
    () =>
      products.filter((p) =>
        p.name.toLowerCase().includes(search.toLowerCase()) || (p.code || '').toLowerCase().includes(search.toLowerCase())
      ),
    [products, search]
  )

  const addProduct = (product: Product, qty: number = 1) => {
    const existing = selected.find((s) => s.product.id === product.id)
    if (existing) {
      setSelected(selected.map((s) => (s.product.id === product.id ? { ...s, qty: s.qty + qty } : s)))
    } else {
      setSelected([...selected, { product, qty }])
    }
    commit()
  }

  const removeItem = (id: string) => {
    setSelected(selected.filter((s) => s.product.id !== id))
    commit()
  }

  const setQty = (id: string, qty: number) => {
    if (qty < 1) {
      removeItem(id)
      return
    }
    setSelected(selected.map((s) => (s.product.id === id ? { ...s, qty } : s)))
    commit()
  }

  const commit = () => {
    void onChange?.([...selected])
  }

  const toggle = () => {
    setCollapsed((c) => !c)
    if (!collapsed && inputRef.current) inputRef.current.focus()
  }

  const total = useMemo(
    () => selected.reduce((s, it) => s + it.product.rate * it.qty, 0),
    [selected]
  )

  return (
    <div className={`ps-selector ${collapsed ? 'ps-collapsed' : ''}`}>
      <div className="ps-header" onClick={toggle} role="button" tabIndex={0} onKeyDown={(e) => (e.key === 'Enter' ? toggle() : null)}>
        <span className="ps-title">{label}</span>
        <span className="ps-toggle">{collapsed ? '▸' : '▾'}</span>
      </div>
      <div className="ps-body">
        {error && <div className="error-banner">{error}</div>}
        <input
          ref={inputRef}
          className="input ps-search"
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search products…"
          autoFocus={!collapsed}
        />
        {visible.length === 0 ? (
          <div className="ps-empty">{search ? 'No matching products' : 'No products available'}</div>
        ) : (
          <div className="ps-list">
            {visible.map((p) => (
              <div key={p.id} className="ps-item">
                <div className="ps-info">
                  <div className="ps-name">{p.name}</div>
                  <div className="ps-meta">
                    {p.code} · ₹{p.rate}{p.gst_percent ? ` · GST ${p.gst_percent}%` : ''}
                  </div>
                </div>
                <input
                  className="input ps-qty"
                  type="number"
                  min={1}
                  value={addQty}
                  onChange={(e) => setAddQty(Math.max(1, Number(e.target.value) || 1))}
                />
                <button type="button" className="btn btn-sm ps-add" onClick={() => addProduct(p, addQty)}>
                  Add
                </button>
              </div>
            ))}
          </div>
        )}
        {selected.length > 0 && (
          <div className="ps-selected">
            <div className="ps-selected-title">Selected ({selected.length}) · ₹ {total.toFixed(2)}</div>
            <div className="ps-selected-list">
              {selected.map((it) => (
                <div key={it.product.id} className="ps-selected-item">
                  <span>
                    {it.product.name} × {it.qty}
                  </span>
                  <button
                    type="button"
                    className="ps-remove"
                    onClick={() => removeItem(it.product.id)}
                    title="Remove"
                  >
                    ×
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
