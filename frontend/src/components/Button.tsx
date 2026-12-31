import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { Icon, Spinner, type IconName } from './Icon'

export type Variant = 'primary' | 'dark' | 'outline' | 'danger' | 'go' | 'ghost'
export type Size = 'md' | 'lg'

const BASE =
  'inline-flex items-center justify-center gap-2 rounded-[14px] font-extrabold select-none ' +
  'transition-[transform,box-shadow] active:translate-y-[2px] ' +
  'disabled:opacity-45 disabled:pointer-events-none ' +
  'focus-visible:outline-3 focus-visible:outline-offset-2 focus-visible:outline-sign'

const SIZES: Record<Size, string> = {
  md: 'min-h-12 px-4 text-base',
  lg: 'min-h-14 px-5 text-lg',
}

const VARIANTS: Record<Variant, string> = {
  primary:
    'bg-beacon text-ink border-2 border-ink shadow-[0_3px_0_0_var(--color-ink)] active:shadow-[0_1px_0_0_var(--color-ink)]',
  dark: 'bg-ink text-white border-2 border-ink',
  outline: 'bg-surface text-ink border-2 border-ink',
  danger: 'bg-stop text-white border-2 border-ink',
  go: 'bg-go text-white border-2 border-ink shadow-[0_3px_0_0_var(--color-ink)] active:shadow-[0_1px_0_0_var(--color-ink)]',
  ghost: 'bg-transparent text-ink underline underline-offset-4 decoration-2',
}

export function buttonClass(variant: Variant = 'primary', size: Size = 'md', full = false): string {
  return `${BASE} ${SIZES[size]} ${VARIANTS[variant]} ${full ? 'w-full' : ''}`
}

interface Props extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant
  size?: Size
  full?: boolean
  loading?: boolean
  icon?: IconName
  children?: ReactNode
}

export function Button({
  variant = 'primary', size = 'md', full = false, loading = false, icon, children, className = '',
  disabled, type = 'button', ...rest
}: Props) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      className={`${buttonClass(variant, size, full)} ${className}`}
      {...rest}
    >
      {loading ? <Spinner /> : icon ? <Icon name={icon} /> : null}
      {children}
    </button>
  )
}
