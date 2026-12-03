import { useEffect, useState, type Dispatch, type FormEvent, type SetStateAction } from 'react'
import {
  Activity,
  AlertTriangle,
  Bell,
  Check,
  ChevronDown,
  ChevronRight,
  CircleHelp,
  Clock3,
  Cpu,
  LayoutDashboard,
  LoaderCircle,
  Plus,
  RefreshCw,
  Router,
  Search,
  Server,
  ShieldCheck,
  SlidersHorizontal,
  X,
  Zap,
} from 'lucide-react'
import './Dashboard.css'

type DeviceType = 'router' | 'switch' | 'server'
type DeviceStatus = 'online' | 'offline'
type ViewName = 'overview' | 'devices' | 'alerts'
type StatusFilter = 'all' | DeviceStatus

type Device = {
  device_id: string
  name: string
  device_type: DeviceType
  ip_address: string
  status: DeviceStatus
}

type DeviceSummary = {
  total_devices: number
  online_count: number
  offline_count: number
  device_types: DeviceType[]
}

type Alert = {
  device_id: string
  message: string
  timestamp: string
}

type DashboardData = {
  devices: Device[]
  summary: DeviceSummary
  alerts: Alert[]
  apiState: 'loading' | 'online' | 'offline'
  error: string
  lastRequestId: string
}

type ApiResult<T> = {
  data: T
  requestId: string | null
}

const initialData: DashboardData = {
  devices: [],
  summary: { total_devices: 0, online_count: 0, offline_count: 0, device_types: [] },
  alerts: [],
  apiState: 'loading',
  error: '',
  lastRequestId: '',
}

function formatApiError(payload: unknown, status: number): string {
  if (typeof payload === 'object' && payload !== null && 'detail' in payload) {
    const { detail } = payload
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail)) {
      const messages = detail.flatMap((item) => {
        if (typeof item !== 'object' || item === null) return []
        const error = item as { loc?: unknown; msg?: unknown }
        if (typeof error.msg !== 'string') return []
        const location = Array.isArray(error.loc)
          ? error.loc.filter((part): part is string | number => typeof part === 'string' || typeof part === 'number')
            .filter((part) => part !== 'body')
            .join('.')
          : ''
        return [location ? `${location}: ${error.msg}` : error.msg]
      })
      if (messages.length > 0) return messages.join('; ')
    }
  }
  return `Request failed with status ${status}`
}

function isValidIPv4(address: string): boolean {
  const octets = address.split('.')
  return octets.length === 4 && octets.every((octet) => {
    if (!/^(0|[1-9]\d{0,2})$/.test(octet)) return false
    const value = Number(octet)
    return value <= 255
  })
}

async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<ApiResult<T>> {
  const headers = new Headers(init.headers)
  headers.set('X-Request-ID', crypto.randomUUID())
  if (init.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json')

  const response = await fetch(`/api${path}`, { ...init, headers })
  const requestId = response.headers.get('X-Request-ID')
  const payload = await response.json().catch(() => null)
  if (!response.ok) {
    throw new Error(formatApiError(payload, response.status))
  }
  return { data: payload as T, requestId }
}

async function loadDashboard(
  setData: Dispatch<SetStateAction<DashboardData>>,
  setRefreshing: Dispatch<SetStateAction<boolean>>,
) {
  setRefreshing(true)
  setData((current) => ({ ...current, error: '' }))
  try {
    const [health, summary, alerts] = await Promise.all([
      apiRequest<{ status: 'ok' }>('/health'),
      apiRequest<DeviceSummary>('/devices/summary'),
      apiRequest<Alert[]>('/alerts'),
    ])
    setData((current) => ({
      ...current,
      summary: summary.data,
      alerts: alerts.data,
      apiState: health.data.status === 'ok' ? 'online' : 'offline',
      error: '',
      lastRequestId: alerts.requestId ?? summary.requestId ?? health.requestId ?? current.lastRequestId,
    }))
  } catch (requestError) {
    setData((current) => ({
      ...current,
      apiState: 'offline',
      error: requestError instanceof Error ? requestError.message : 'Unable to reach the API',
    }))
  } finally {
    setRefreshing(false)
  }
}

function formatTime(value: string) {
  return new Intl.DateTimeFormat(undefined, {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  }).format(new Date(value))
}

function deviceIcon(type: DeviceType) {
  if (type === 'router') return Router
  if (type === 'switch') return Cpu
  return Server
}

function Dashboard() {
  const [data, setData] = useState(initialData)
  const [isRefreshing, setIsRefreshing] = useState(true)
  const [isLoadingInventory, setIsLoadingInventory] = useState(true)
  const [activeView, setActiveView] = useState<ViewName>('overview')
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all')
  const [typeFilter, setTypeFilter] = useState<'all' | DeviceType>('all')
  const [search, setSearch] = useState('')
  const [inventoryRefreshKey, setInventoryRefreshKey] = useState(0)
  const [showForm, setShowForm] = useState(false)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [formError, setFormError] = useState('')
  const [workingDeviceId, setWorkingDeviceId] = useState('')
  const [successMessage, setSuccessMessage] = useState('')

  useEffect(() => {
    void loadDashboard(setData, setIsRefreshing)
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    const params = new URLSearchParams()
    const searchTerm = search.trim()
    if (searchTerm) params.set('search', searchTerm)
    if (statusFilter !== 'all') params.set('status', statusFilter)
    if (typeFilter !== 'all') params.set('device_type', typeFilter)
    const query = params.toString()

    setIsLoadingInventory(true)
    const timeoutId = window.setTimeout(async () => {
      setData((current) => ({ ...current, error: '' }))
      try {
        const result = await apiRequest<Device[]>(`/devices${query ? `?${query}` : ''}`, {
          signal: controller.signal,
        })
        if (!controller.signal.aborted) {
          setData((current) => ({
            ...current,
            devices: result.data,
            error: '',
            lastRequestId: result.requestId ?? current.lastRequestId,
          }))
        }
      } catch (requestError) {
        if (!controller.signal.aborted) {
          setData((current) => ({
            ...current,
            error: requestError instanceof Error ? requestError.message : 'Unable to load devices',
          }))
        }
      } finally {
        if (!controller.signal.aborted) setIsLoadingInventory(false)
      }
    }, searchTerm ? 250 : 0)

    return () => {
      window.clearTimeout(timeoutId)
      controller.abort()
    }
  }, [search, statusFilter, typeFilter, inventoryRefreshKey])

  const onlinePercent = data.summary.total_devices
    ? Math.round((data.summary.online_count / data.summary.total_devices) * 100)
    : 0

  function refresh() {
    void loadDashboard(setData, setIsRefreshing)
    setInventoryRefreshKey((current) => current + 1)
  }

  function changeView(view: ViewName) {
    setActiveView(view)
  }

  function clearFilters() {
    setSearch('')
    setStatusFilter('all')
    setTypeFilter('all')
  }

  async function toggleDeviceStatus(device: Device) {
    setWorkingDeviceId(device.device_id)
    setData((current) => ({ ...current, error: '' }))
    try {
      const nextStatus: DeviceStatus = device.status === 'online' ? 'offline' : 'online'
      await apiRequest<Device>(`/devices/${encodeURIComponent(device.device_id)}/status`, {
        method: 'PATCH',
        body: JSON.stringify({ status: nextStatus }),
      })
      setSuccessMessage(`${device.name} marked ${nextStatus}.`)
      await loadDashboard(setData, setIsRefreshing)
      setInventoryRefreshKey((current) => current + 1)
    } catch (requestError) {
      setData((current) => ({ ...current, error: requestError instanceof Error ? requestError.message : 'Unable to update device status' }))
    } finally {
      setWorkingDeviceId('')
    }
  }

  async function registerDevice(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setFormError('')
    const formData = new FormData(event.currentTarget)
    const payload = {
      device_id: String(formData.get('device_id')).trim(),
      name: String(formData.get('name')).trim(),
      device_type: formData.get('device_type') as DeviceType,
      ip_address: String(formData.get('ip_address')).trim(),
      status: formData.get('status') as DeviceStatus,
    }

    if (!payload.device_id || !payload.name) {
      setFormError('Device ID and device name are required.')
      return
    }
    if (!isValidIPv4(payload.ip_address)) {
      setFormError('Enter a valid IPv4 address, such as 192.168.1.10.')
      return
    }

    setIsSubmitting(true)
    try {
      const result = await apiRequest<Device>('/devices', {
        method: 'POST',
        body: JSON.stringify(payload),
      })
      setShowForm(false)
      setSuccessMessage(`${result.data.name} added to your network.`)
      await loadDashboard(setData, setIsRefreshing)
      setInventoryRefreshKey((current) => current + 1)
    } catch (requestError) {
      setFormError(
        requestError instanceof TypeError
          ? 'Unable to reach the NetPulse API. Check your connection and try again.'
          : requestError instanceof Error
            ? requestError.message
            : 'Unable to register device.',
      )
    } finally {
      setIsSubmitting(false)
    }
  }

  const pageTitle = activeView === 'devices' ? 'Device inventory' : activeView === 'alerts' ? 'Alert log' : 'Network overview'
  const hasActiveFilters = search.trim() !== '' || statusFilter !== 'all' || typeFilter !== 'all'

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#overview" onClick={() => changeView('overview')}>
          <span className="brand-mark"><Activity size={21} strokeWidth={2.5} /></span>
          <span className="brand-name">netpulse<span>.</span></span>
        </a>

        <div className="workspace-switcher">
          <span className="workspace-avatar">N</span>
          <span className="workspace-copy"><strong>Northstar Labs</strong><small>Workspace</small></span>
          <ChevronDown size={16} />
        </div>

        <p className="nav-caption">MONITOR</p>
        <nav className="sidebar-nav" aria-label="Main navigation">
          <button className={`nav-item ${activeView === 'overview' ? 'active' : ''}`} onClick={() => changeView('overview')} title="Overview">
            <LayoutDashboard size={18} /><span>Overview</span>
          </button>
          <button className={`nav-item ${activeView === 'devices' ? 'active' : ''}`} onClick={() => changeView('devices')} title="Devices">
            <Server size={18} /><span>Devices</span><span className="nav-count">{data.summary.total_devices}</span>
          </button>
          <button className={`nav-item ${activeView === 'alerts' ? 'active' : ''}`} onClick={() => changeView('alerts')} title="Alerts">
            <Bell size={18} /><span>Alerts</span>{data.alerts.length > 0 && <span className="nav-count alert-count">{data.alerts.length}</span>}
          </button>
        </nav>

        <div className="sidebar-bottom">
          <div className="sidebar-health">
            <span className={`health-dot ${data.apiState}`} />
            <div><strong>{data.apiState === 'online' ? 'All systems normal' : data.apiState === 'loading' ? 'Connecting to API' : 'API unavailable'}</strong><small>Network status</small></div>
          </div>
          <a className="help-link" href="http://127.0.0.1:8000/docs" target="_blank" rel="noreferrer">
            <CircleHelp size={17} /><span>API documentation</span>
          </a>
          <div className="profile-row">
            <div className="profile-avatar">KS</div>
            <div className="profile-copy"><strong>Network Admin</strong><small>Administrator</small></div>
            <span className="profile-menu" aria-hidden="true">···</span>
          </div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="crumb"><span>Workspace</span><span className="crumb-slash">/</span><strong>{pageTitle}</strong></div>
          <div className="topbar-right">
            <span className={`api-pill ${data.apiState}`}><span className="health-dot" />{data.apiState === 'online' ? 'API connected' : data.apiState === 'loading' ? 'Connecting' : 'API offline'}</span>
            <span className="topbar-divider" />
            <div className="topbar-date"><Clock3 size={15} /><span>{new Intl.DateTimeFormat(undefined, { weekday: 'short', month: 'short', day: 'numeric' }).format(new Date())}</span></div>
          </div>
        </header>

        <div className="page-content">
          <div className="page-heading">
            <div>
              <p className="eyebrow">NETWORK OPERATIONS</p>
              <h1>{pageTitle}<span className="heading-period">.</span></h1>
              <p className="page-subtitle">A clear read on what is happening across your infrastructure.</p>
            </div>
            <div className="heading-actions">
              <button className="icon-button refresh-button" onClick={refresh} disabled={isRefreshing} title="Refresh data" aria-label="Refresh data">
                <RefreshCw size={17} className={isRefreshing ? 'spin' : ''} />
              </button>
              <button className="primary-button" onClick={() => { setFormError(''); setShowForm(true) }}><Plus size={17} /> Add device</button>
            </div>
          </div>

          {data.error && <div className="notice error-notice" role="alert"><AlertTriangle size={17} /><span>{data.error}</span><button onClick={refresh}>Retry</button></div>}
          {successMessage && <div className="notice success-notice" role="status"><Check size={17} /><span>{successMessage}</span><button aria-label="Dismiss message" onClick={() => setSuccessMessage('')}><X size={15} /></button></div>}

          {activeView !== 'alerts' && <section className="metrics-grid" aria-label="Network summary">
            <article className="metric-card metric-total">
              <div className="metric-top"><span className="metric-icon"><Server size={18} /></span><span className="metric-label">TOTAL DEVICES</span><span className="metric-arrow"><Activity size={15} /></span></div>
              <div className="metric-value">{isRefreshing && data.devices.length === 0 ? '—' : data.summary.total_devices}</div>
              <div className="metric-foot"><span className="metric-note">Registered in inventory</span></div>
            </article>
            <article className="metric-card metric-online">
              <div className="metric-top"><span className="metric-icon"><Zap size={18} /></span><span className="metric-label">ONLINE NOW</span><span className="metric-arrow"><Activity size={15} /></span></div>
              <div className="metric-value">{isRefreshing && data.devices.length === 0 ? '—' : data.summary.online_count}</div>
              <div className="metric-foot"><span className="status-dot online-dot" /> <span className="metric-note">{onlinePercent}% of your network</span></div>
            </article>
            <article className="metric-card metric-offline">
              <div className="metric-top"><span className="metric-icon"><AlertTriangle size={18} /></span><span className="metric-label">NEEDS ATTENTION</span><span className="metric-arrow"><Bell size={15} /></span></div>
              <div className="metric-value">{isRefreshing && data.devices.length === 0 ? '—' : data.summary.offline_count}</div>
              <div className="metric-foot"><span className="metric-note">{data.alerts.length} recent {data.alerts.length === 1 ? 'alert' : 'alerts'}</span></div>
            </article>
          </section>}

          {activeView === 'alerts' ? <AlertPanel alerts={data.alerts} expanded /> : (
            <div className={`dashboard-grid ${activeView === 'devices' ? 'devices-view' : ''}`}>
              <section className="device-panel">
                <div className="panel-heading">
                  <div><p className="eyebrow">INVENTORY</p><h2>{activeView === 'overview' ? 'Your devices' : 'All devices'} <span className="heading-count">{data.summary.total_devices}</span></h2></div>
                  {isLoadingInventory && <span className="inventory-loading" role="status"><LoaderCircle size={13} className="spin" /> Updating</span>}
                  {activeView === 'overview' && <button className="text-button" onClick={() => changeView('devices')}>View all <ChevronRight size={15} /></button>}
                </div>

                <div className="table-toolbar">
                  <div className="search-box"><Search size={16} /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search name, ID, or IP..." aria-label="Search devices by name, ID, or IP address" /></div>
                  <div className="filter-tools">
                    <div className="segmented-control" role="group" aria-label="Filter by status">
                      {(['all', 'online', 'offline'] as const).map((filter) => <button key={filter} className={statusFilter === filter ? 'selected' : ''} onClick={() => setStatusFilter(filter)}>{filter === 'all' ? 'All' : filter}</button>)}
                    </div>
                    <label className="select-wrap" title="Filter by device type"><SlidersHorizontal size={15} /><select value={typeFilter} onChange={(event) => setTypeFilter(event.target.value as 'all' | DeviceType)} aria-label="Filter by device type"><option value="all">All types</option><option value="router">Routers</option><option value="switch">Switches</option><option value="server">Servers</option></select><ChevronDown size={13} /></label>
                    <button className="clear-filters" onClick={clearFilters} disabled={!hasActiveFilters}>Clear filters</button>
                  </div>
                </div>

                <div className="table-scroll">
                  <table className="device-table" aria-busy={isLoadingInventory}>
                    <thead><tr><th>DEVICE</th><th>TYPE</th><th>IP ADDRESS</th><th>STATUS</th><th><span className="sr-only">Actions</span></th></tr></thead>
                    <tbody>
                      {data.devices.map((device) => {
                        const Icon = deviceIcon(device.device_type)
                        return <tr key={device.device_id}>
                          <td><div className="device-cell"><span className={`device-avatar ${device.device_type}`}><Icon size={17} /></span><span className="device-info"><strong>{device.name}</strong><small>{device.device_id}</small></span></div></td>
                          <td><span className="type-label">{device.device_type}</span></td>
                          <td className="ip-cell">{device.ip_address}</td>
                          <td><span className={`status-badge ${device.status}`}><span className="status-dot" />{device.status}</span></td>
                          <td className="action-cell"><button className="row-action" disabled={workingDeviceId === device.device_id} onClick={() => void toggleDeviceStatus(device)} title={`Mark ${device.status === 'online' ? 'offline' : 'online'}`} aria-label={`Mark ${device.name} ${device.status === 'online' ? 'offline' : 'online'}`}>{workingDeviceId === device.device_id ? <LoaderCircle size={16} className="spin" /> : <Zap size={16} />}</button></td>
                        </tr>
                      })}
                      {!isLoadingInventory && data.devices.length === 0 && <tr><td className="empty-cell" colSpan={5}>
                        <strong>{hasActiveFilters ? 'No devices match these filters.' : 'No devices registered yet.'}</strong>
                        <span>{hasActiveFilters ? 'Try adjusting your search or filters.' : 'Add a device to get started.'}</span>
                        {hasActiveFilters && <button className="empty-clear-button" onClick={clearFilters}>Clear filters</button>}
                      </td></tr>}
                      {isLoadingInventory && data.devices.length === 0 && <tr><td className="empty-cell loading-cell" colSpan={5}><LoaderCircle size={17} className="spin" /> Loading devices</td></tr>}
                    </tbody>
                  </table>
                </div>

              </section>

              {activeView === 'overview' && <aside className="overview-aside">
                <section className="network-panel">
                  <div className="panel-heading compact-heading"><div><p className="eyebrow">LIVE STATUS</p><h2>Network health</h2></div><span className="signal-icon"><Activity size={17} /></span></div>
                  <div className="health-summary"><div><strong>{data.apiState === 'online' ? 'Operational' : data.apiState === 'loading' ? 'Checking' : 'Unavailable'}</strong><span>Backend connection</span></div><span className={`health-check ${data.apiState}`}><ShieldCheck size={19} /></span></div>
                  <div className="health-meter-label"><span>Device availability</span><strong>{onlinePercent}%</strong></div>
                  <div className="health-meter"><span style={{ width: `${onlinePercent}%` }} /></div>
                  <div className="health-legend"><span><i className="legend-online" />Online <b>{data.summary.online_count}</b></span><span><i className="legend-offline" />Offline <b>{data.summary.offline_count}</b></span></div>
                </section>

                <AlertPanel alerts={data.alerts} />

                <div className="trace-note"><span className="trace-icon"><Activity size={15} /></span><span><strong>Request tracing active</strong><small>{data.lastRequestId ? `Latest ID · ${data.lastRequestId.slice(0, 18)}` : 'Requests include an X-Request-ID'}</small></span><Check size={15} /></div>
              </aside>}
            </div>
          )}
        </div>
      </main>

      {showForm && <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setShowForm(false) }}>
        <form className="device-modal" role="dialog" aria-modal="true" aria-labelledby="form-title" onSubmit={(event) => void registerDevice(event)}>
          <div className="modal-heading"><div><p className="eyebrow">INVENTORY</p><h2 id="form-title">Add a device</h2></div><button type="button" className="icon-button" onClick={() => setShowForm(false)} title="Close dialog" aria-label="Close dialog"><X size={18} /></button></div>
          <p className="modal-description">Register a device to start tracking its status.</p>
          {formError && <div className="form-error" role="alert"><AlertTriangle size={16} />{formError}</div>}
          <label className="form-field"><span>Device name</span><input name="name" placeholder="Core switch" required maxLength={120} /></label>
          <label className="form-field"><span>Device ID</span><input name="device_id" placeholder="switch-01" required maxLength={120} /></label>
          <div className="form-row">
            <label className="form-field"><span>Device type</span><select name="device_type" defaultValue="router"><option value="router">Router</option><option value="switch">Switch</option><option value="server">Server</option></select></label>
            <label className="form-field"><span>Initial status</span><select name="status" defaultValue="online"><option value="online">Online</option><option value="offline">Offline</option></select></label>
          </div>
          <label className="form-field"><span>IPv4 address</span><input name="ip_address" placeholder="192.168.1.10" inputMode="decimal" required /></label>
          <div className="modal-actions"><button type="button" className="secondary-button" onClick={() => setShowForm(false)}>Cancel</button><button type="submit" className="primary-button" disabled={isSubmitting}>{isSubmitting ? <LoaderCircle size={16} className="spin" /> : <Plus size={16} />}{isSubmitting ? 'Adding...' : 'Add device'}</button></div>
        </form>
      </div>}
    </div>
  )
}

function AlertPanel({ alerts, expanded = false }: { alerts: Alert[]; expanded?: boolean }) {
  const displayedAlerts = expanded ? alerts : alerts.slice(0, 4)

  return <section className={`alert-panel ${expanded ? 'expanded-alerts' : ''}`}>
    <div className="panel-heading compact-heading"><div><p className="eyebrow">ACTIVITY</p><h2>Recent alerts <span className="heading-count">{alerts.length}</span></h2></div><span className="alert-heading-icon"><Bell size={16} /></span></div>
    {displayedAlerts.length > 0 ? <div className="alert-list">{displayedAlerts.map((alert, index) => <article className="alert-item" key={`${alert.device_id}-${alert.timestamp}-${index}`}>
      <span className="alert-symbol"><AlertTriangle size={16} /></span>
      <div className="alert-copy"><strong>{alert.device_id}</strong><p>{alert.message}</p><time dateTime={alert.timestamp}>{formatTime(alert.timestamp)}</time></div>
    </article>)}</div> : <div className="no-alerts"><span className="no-alerts-icon"><ShieldCheck size={19} /></span><strong>Quiet on the network</strong><p>No device alerts to review.</p></div>}
    {alerts.length > 4 && !expanded && <p className="alert-more">+{alerts.length - 4} more alerts in the log</p>}
  </section>
}

export default Dashboard