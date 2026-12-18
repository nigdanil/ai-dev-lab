export type Product = {
  id: number;
  slug: string;
  name: string;
  category: 'coffee' | 'dessert';
  description: string;
  price_cents: number;
};
export type User = { id: number; email: string };
export type Order = {
  id: number;
  created_at: string;
  total_cents: number;
  items: { product_id: number; name: string; unit_price_cents: number; quantity: number }[];
};

export class ApiError extends Error {
  constructor(public readonly status: number, public readonly detail: string) {
    super(detail);
  }
}

export async function api<T>(path: string, method = 'GET', body?: unknown, signal?: AbortSignal): Promise<T> {
  const response = await fetch('/api/' + path, {
    method,
    credentials: 'same-origin',
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal,
    cache: 'no-store',
  });
  const result = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(response.status, typeof result?.error === 'string' ? result.error : '');
  if (result === null) throw new Error('Empty API response');
  return result as T;
}

export function message(error: unknown): string {
  if (error instanceof ApiError) {
    switch (error.status) {
      case 400: return 'Проверьте введённые данные.';
      case 401: return 'Неверные данные или сессия завершилась.';
      case 403: return 'Откройте сайт по адресу http://127.0.0.1:8082.';
      case 409: return error.detail === 'email already registered'
        ? 'Этот email уже зарегистрирован. Войдите в аккаунт.'
        : 'Один из товаров больше недоступен. Обновите меню.';
      case 429: return 'Слишком много попыток. Подождите минуту.';
    }
  }
  return 'Не удалось связаться с сервисом. Попробуйте позже.';
}
