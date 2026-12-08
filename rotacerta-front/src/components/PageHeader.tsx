type PageHeaderProps = {
	title: string
	description: string
}

export function PageHeader({ title, description }: PageHeaderProps) {
	return (
		<div className='space-y-1'>
			<title>{`${title} · Atacadista Vasconcelos`}</title>
			<h1 className='text-2xl font-semibold tracking-tight'>{title}</h1>
			<p className='text-sm text-muted-foreground'>{description}</p>
		</div>
	)
}
