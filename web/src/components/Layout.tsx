import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Activity,
  CircleHelp,
  Files,
  FileSearch,
  Gauge,
  House,
  Layers,
  LogOut,
  type LucideIcon,
  Monitor,
  Moon,
  ShieldCheck,
  Sun,
  TextSearch,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, ScrollRestoration, useLocation, useNavigate } from 'react-router'

import { api, unwrap } from '../api/client'
import { setToken, useSignedIn } from '../api/session'

interface NavItem {
  to: string
  label: string
  icon: LucideIcon
}

const SECTIONS: { title: string; links: NavItem[] }[] = [
  {
    title: 'Explore the data',
    links: [
      { to: '/', label: 'Home', icon: House },
      { to: '/reports', label: 'Search reports', icon: FileSearch },
      { to: '/signals', label: 'Safety signals', icon: Activity },
      { to: '/groups', label: 'Report groups', icon: Layers },
    ],
  },
  {
    title: 'Check your own',
    links: [
      { to: '/analyze', label: 'Check a report', icon: TextSearch },
      { to: '/batches', label: 'Check many reports', icon: Files },
    ],
  },
  {
    title: 'Help',
    links: [
      { to: '/guide', label: 'Guide', icon: CircleHelp },
      { to: '/models', label: 'How accurate is it?', icon: Gauge },
    ],
  },
]
const ADMIN = {
  title: 'Admin',
  links: [{ to: '/admin', label: 'Accounts', icon: ShieldCheck }],
}

export function useMe() {
  const signedIn = useSignedIn()
  return useQuery({
    queryKey: ['me'],
    queryFn: () => unwrap(api.GET('/api/auth/me')),
    enabled: signedIn,
  })
}

const THEMES = [
  { value: '', label: 'System theme', icon: Monitor },
  { value: 'light', label: 'Light theme', icon: Sun },
  { value: 'dark', label: 'Dark theme', icon: Moon },
]

function ThemeButton() {
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme ?? '')
  const at = Math.max(
    0,
    THEMES.findIndex((t) => t.value === theme),
  )
  const current = THEMES[at]
  const next = THEMES[(at + 1) % THEMES.length]
  if (!current || !next) return null
  const change = () => {
    if (next.value) {
      document.documentElement.dataset.theme = next.value
      localStorage.setItem('theme', next.value)
    } else {
      delete document.documentElement.dataset.theme
      localStorage.removeItem('theme')
    }
    setTheme(next.value)
  }
  return (
    <button
      className="hover:bg-sunken rounded-lg p-2"
      onClick={change}
      title={current.label}
      aria-label={`${current.label}. Switch to ${next.label.toLowerCase()}`}
    >
      <current.icon className="size-4" aria-hidden />
    </button>
  )
}

function Account() {
  const signedIn = useSignedIn()
  const me = useMe()
  const client = useQueryClient()
  const navigate = useNavigate()
  const location = useLocation()
  if (!signedIn) {
    const from = location.pathname === '/login' ? '/' : location.pathname + location.search
    return (
      <Link className="button" to="/login" state={{ from }}>
        Sign in
      </Link>
    )
  }
  const signOut = async () => {
    await api.POST('/api/auth/logout').catch(() => undefined)
    setToken(null)
    client.clear() // nothing private may remain for the next person at this browser
    void navigate('/')
  }
  return (
    <div className="flex min-w-0 items-center gap-1">
      <span className="text-muted hidden min-w-0 truncate text-xs sm:block" title={me.data?.email}>
        {me.data?.email}
      </span>
      <button
        className="hover:bg-sunken rounded-lg p-2"
        onClick={signOut}
        aria-label="Sign out"
        title="Sign out"
      >
        <LogOut className="size-4" aria-hidden />
      </button>
    </div>
  )
}

export function Layout() {
  const me = useMe()
  const { pathname } = useLocation()
  useEffect(() => {
    // On a phone the menu scrolls sideways; keep the current page in view. Only the menu may move:
    // scrollIntoView would also scroll the page.
    const link = document.querySelector<HTMLElement>('nav [aria-current=page]')
    const menu = link?.closest('nav')
    if (link && menu) {
      const [item, frame] = [link.getBoundingClientRect(), menu.getBoundingClientRect()]
      menu.scrollLeft += item.left - frame.left - (frame.width - item.width) / 2
    }
  }, [pathname])
  const sections = me.data?.role === 'admin' ? [...SECTIONS, ADMIN] : SECTIONS
  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[14rem_minmax(0,1fr)]">
      <a
        href="#main"
        className="bg-accent text-accent-ink fixed top-2 left-2 z-50 -translate-y-20 rounded-lg px-4 py-2 focus:translate-y-0"
      >
        Skip to content
      </a>
      <header className="border-line bg-surface flex flex-col border-b lg:sticky lg:top-0 lg:h-dvh lg:border-r lg:border-b-0">
        <div className="flex items-center justify-between px-4 py-3 lg:px-5 lg:py-5">
          <Link to="/" className="flex items-center gap-2.5 text-base font-semibold tracking-tight">
            <img src="/favicon.svg" alt="" className="size-7" /> ADEGuard
          </Link>
          <div className="flex items-center gap-1 lg:hidden">
            <ThemeButton />
            <Account />
          </div>
        </div>
        <nav
          aria-label="Main"
          className="overflow-x-auto px-3 pb-2 [scrollbar-width:none] lg:flex-1"
        >
          <div className="flex gap-1 lg:flex-col lg:gap-5">
            {sections.map(({ title, links }) => (
              <div key={title}>
                <p className="text-muted hidden px-3 pb-1 text-xs lg:block">{title}</p>
                <ul className="flex gap-1 lg:flex-col" aria-label={title}>
                  {links.map(({ to, label, icon: Icon }) => (
                    <li key={to}>
                      <NavLink
                        to={to}
                        end={to === '/'}
                        className={({ isActive }) =>
                          `flex items-center gap-2.5 rounded-lg px-3 py-2 font-medium whitespace-nowrap ${
                            isActive ? 'bg-accent-wash text-accent' : 'text-muted hover:bg-sunken'
                          }`
                        }
                      >
                        <Icon className="hidden size-4 sm:block" aria-hidden /> {label}
                      </NavLink>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </nav>
        <div className="border-line hidden items-center justify-between gap-2 border-t p-3 lg:flex">
          <Account />
          <ThemeButton />
        </div>
      </header>
      <div className="flex min-h-dvh min-w-0 flex-col">
        <main
          id="main"
          tabIndex={-1}
          className="mx-auto w-full max-w-6xl flex-1 p-4 outline-none sm:p-8"
        >
          <Outlet />
        </main>
        <footer className="text-muted mx-auto w-full max-w-6xl px-4 pb-6 text-xs leading-relaxed sm:px-8">
          Data from the Vaccine Adverse Event Reporting System (VAERS), run by the CDC and FDA.
          Anyone can submit a report, and reports are not verified. A report does not show that a
          vaccine caused an event. This is a research demo, not medical advice.
        </footer>
      </div>
      {/* Every page opened directly has the key "default". Without its address in the key, it would get
          the scroll position of whichever page was opened directly before it. */}
      <ScrollRestoration
        getKey={({ key, pathname, hash }) => (key === 'default' ? pathname + hash : key)}
      />
    </div>
  )
}
