import { Truck } from 'lucide-react'
import { Link, NavLink, Outlet } from 'react-router'
import { SyncAlert } from '@/components/SyncAlert'
import { SyncStatus } from '@/components/SyncStatus'
import { buttonVariants } from '@/components/ui/button'
import { cn } from '@/lib/utils'

const NAV_ITEMS = [
	{ to: '/entregas', label: 'Entregas' },
	{ to: '/requisicoes', label: 'Requisições' },
]

export function AppLayout() {
	return (
		<div className='min-h-svh'>
			<header className='sticky top-0 z-10 border-b bg-background'>
				<div className='mx-auto flex h-14 max-w-7xl items-center gap-6 px-4'>
					<Link to='/entregas' className='flex items-center gap-2 font-semibold'>
						<Truck className='size-5' />
						<span>Atacadista Vasconcelos</span>
					</Link>
					<nav className='flex items-center gap-1'>
						{NAV_ITEMS.map((item) => (
							<NavLink
								key={item.to}
								to={item.to}
								end
								className={cn(
									buttonVariants({ variant: 'ghost' }),
									'text-muted-foreground aria-[current=page]:bg-muted aria-[current=page]:text-foreground',
								)}
							>
								{item.label}
							</NavLink>
						))}
					</nav>
					<div className='ml-auto'>
						<SyncStatus />
					</div>
				</div>
				<SyncAlert />
			</header>
			<main className='mx-auto max-w-7xl px-4 py-6'>
				<Outlet />
			</main>
		</div>
	)
}
