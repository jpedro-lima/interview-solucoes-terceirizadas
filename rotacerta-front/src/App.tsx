import {
	QueryCache,
	QueryClient,
	QueryClientProvider,
} from '@tanstack/react-query'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router'
import { ApiError, POLLING_MS, toastError } from '@/api/axios'
import { AppLayout } from '@/components/AppLayout'
import { Toaster } from '@/components/ui/sonner'
import { FiltersProvider } from '@/context/FiltersProvider'
import { DeliveriesPage } from '@/pages/DeliveriesPage'
import { RequestsPage } from '@/pages/RequestsPage'

// O useQuery do v5 não tem onError: cada hook declara a mensagem em meta.errorMessage
// e o QueryCache mostra o toast uma vez por busca que falhou.
declare module '@tanstack/react-query' {
	interface Register {
		queryMeta: { errorMessage: string }
	}
}

const queryClient = new QueryClient({
	queryCache: new QueryCache({
		onError: (error, query) =>
			toastError(error, query.meta?.errorMessage ?? 'Erro ao carregar os dados'),
	}),
	defaultOptions: {
		queries: {
			refetchInterval: POLLING_MS,
			retry: (failureCount, error) => {
				const definitive =
					error instanceof ApiError && error.status >= 400 && error.status < 500
				return !definitive && failureCount < 1
			},
		},
	},
})

export function App() {
	return (
		<QueryClientProvider client={queryClient}>
			<FiltersProvider>
				<BrowserRouter>
					<Routes>
						<Route element={<AppLayout />}>
							<Route index element={<Navigate to='/entregas' replace />} />
							<Route path='entregas' element={<DeliveriesPage />} />
							<Route path='requisicoes' element={<RequestsPage />} />
							<Route path='*' element={<Navigate to='/entregas' replace />} />
						</Route>
					</Routes>
				</BrowserRouter>
				<Toaster theme='light' richColors />
			</FiltersProvider>
		</QueryClientProvider>
	)
}
