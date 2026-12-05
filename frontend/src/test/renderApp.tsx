import { render } from '@testing-library/react'
import App from '../App'
import { AuthProvider } from '../auth/AuthProvider'

/** The whole app, as main.tsx mounts it. */
export function renderApp() {
  return render(
    <AuthProvider>
      <App />
    </AuthProvider>,
  )
}
