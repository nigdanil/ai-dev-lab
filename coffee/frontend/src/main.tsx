import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { createRoot } from 'react-dom/client';
import { api, ApiError, message } from './api';
import type { Product, Order, User } from './api';
import './style.css';

const money = (cents: number) => new Intl.NumberFormat('ru-RU', {
  style: 'currency', currency: 'RUB', maximumFractionDigits: cents % 100 ? 2 : 0,
  minimumFractionDigits: cents % 100 ? 2 : 0,
}).format(cents / 100);
const date = (value: string) => new Intl.DateTimeFormat('ru-RU', {
  dateStyle: 'medium', timeStyle: 'short',
}).format(new Date(value));

const categories = [
  { id: 'all', label: 'Всё меню' },
  { id: 'coffee', label: 'Кофе' },
  { id: 'dessert', label: 'Десерты' },
] as const;
type Category = typeof categories[number]['id'];
type Cart = Record<number, number>;

function Artwork({ variant }: { variant: string }) {
  const dessert = variant === 'croissant' || variant === 'cheesecake';
  return <div className={'artwork art-' + variant} aria-hidden="true">
    <div className="art-shadow" />
    {dessert
      ? <div className={'pastry ' + variant}><i /><i /><i /></div>
      : <div className="cup"><div className="coffee-surface"><span /></div></div>}
  </div>;
}

function App() {
  const [products, setProducts] = useState<Product[]>([]);
  const [catalogLoading, setCatalogLoading] = useState(true);
  const [catalogError, setCatalogError] = useState('');
  const [category, setCategory] = useState<Category>('all');
  const [cart, setCart] = useState<Cart>({});
  const [user, setUser] = useState<User | null>(null);
  const [sessionLoading, setSessionLoading] = useState(true);
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [accountError, setAccountError] = useState('');
  const [cartError, setCartError] = useState('');
  const [notice, setNotice] = useState('');
  const [orders, setOrders] = useState<Order[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState('');
  const [historyVersion, setHistoryVersion] = useState(0);

  async function loadCatalog(signal?: AbortSignal) {
    setCatalogLoading(true);
    setCatalogError('');
    try {
      const list = await api<Product[]>('products', 'GET', undefined, signal);
      setProducts(list);
      setCart(previous => Object.fromEntries(Object.entries(previous)
        .filter(([id]) => list.some(p => p.id === Number(id)))));
    } catch (error) {
      if (!signal?.aborted) setCatalogError(message(error));
    } finally {
      if (!signal?.aborted) setCatalogLoading(false);
    }
  }

  useEffect(() => {
    const controller = new AbortController();
    void loadCatalog(controller.signal);
    api<User>('me', 'GET', undefined, controller.signal).then(setUser).catch(error => {
      if (!controller.signal.aborted && !(error instanceof ApiError && error.status === 401)) {
        setAccountError(message(error));
      }
    }).finally(() => {
      if (!controller.signal.aborted) setSessionLoading(false);
    });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    setOrders([]);
    setHistoryError('');
    if (!user) { setHistoryLoading(false); return; }
    setHistoryLoading(true);
    api<Order[]>('orders', 'GET', undefined, controller.signal).then(list => {
      if (!controller.signal.aborted) setOrders(list);
    }).catch(error => {
      if (controller.signal.aborted) return;
      if (error instanceof ApiError && error.status === 401) {
        setUser(null);
        setAccountError('Сессия завершилась. Войдите снова.');
      } else setHistoryError(message(error));
    }).finally(() => {
      if (!controller.signal.aborted) setHistoryLoading(false);
    });
    return () => controller.abort();
  }, [user, historyVersion]);

  const lines = products.filter(p => cart[p.id] > 0);
  const quantity = Object.values(cart).reduce((sum, qty) => sum + qty, 0);
  const total = lines.reduce((sum, p) => sum + p.price_cents * cart[p.id], 0);
  const visible = products.filter(p => category === 'all' || p.category === category);

  function changeQuantity(product: Product, change: number) {
    setCartError('');
    setNotice('');
    setCart(previous => {
      const next = { ...previous };
      const count = Object.values(previous).reduce((sum, qty) => sum + qty, 0);
      const current = previous[product.id] ?? 0;
      if (change > 0 && (current >= 10 || count >= 30 || (!current && Object.keys(previous).length >= 20))) return previous;
      const updated = current + change;
      if (updated <= 0) delete next[product.id];
      else next[product.id] = updated;
      return next;
    });
  }

  async function authenticate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || sessionLoading) return;
    setAccountError('');
    const bytes = new TextEncoder().encode(password).length;
    if (bytes < 12 || bytes > 72) {
      setAccountError('Пароль должен содержать от 12 до 72 байт.');
      return;
    }
    setBusy(true);
    try {
      const result = await api<User>(mode, 'POST', { email: email.trim(), password });
      setOrders([]);
      setUser(result);
      setPassword('');
      setEmail('');
    } catch (error) {
      setAccountError(message(error));
    } finally {
      setBusy(false);
    }
  }

  async function logout() {
    if (busy) return;
    setBusy(true);
    setAccountError('');
    try {
      await api('logout', 'POST');
      setOrders([]);
      setUser(null);
      setMode('login');
      setNotice('');
    } catch (error) { setAccountError(message(error)); }
    finally { setBusy(false); }
  }

  async function checkout() {
    if (busy || !user || !lines.length) return;
    setBusy(true);
    setCartError('');
    setNotice('');
    try {
      const result = await api<Order>('orders', 'POST', {
        items: lines.map(p => ({ product_id: p.id, quantity: cart[p.id] })),
      });
      setCart({});
      setNotice('Заказ №' + result.id + ' оформлен · ' + money(result.total_cents));
      setHistoryVersion(v => v + 1);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        setUser(null);
        setOrders([]);
        setAccountError('Сессия завершилась. Войдите снова.');
      }
      if (error instanceof ApiError && error.status === 409) void loadCatalog();
      setCartError(message(error) + (!(error instanceof ApiError) || error.status >= 500
        ? ' Перед повторной отправкой проверьте историю заказов.' : ''));
      setHistoryVersion(v => v + 1);
    } finally { setBusy(false); }
  }

  const limitReached = quantity >= 30 || Object.keys(cart).length >= 20;

  return <>
    <header className="topbar">
      <div className="shell topbar-inner">
        <a href="#" className="brand"><span className="brand-mark" aria-hidden="true">✦</span> Тёплый глоток</a>
        <nav aria-label="Навигация">
          <a href="#menu">Меню</a>
          <a href="#account">Аккаунт</a>
          <a className="nav-cart" href="#cart">Корзина <span>{quantity}</span></a>
        </nav>
      </div>
    </header>
    <main className="shell">
      <section className="hero">
        <div className="hero-text">
          <p className="eyebrow">Кофе и десерты</p>
          <h1>Пауза со вкусом<br />тёплого утра.</h1>
          <p>Выберите любимый кофе, добавьте что-нибудь сладкое и оформите заказ.</p>
          <a className="primary hero-link" href="#menu">Посмотреть меню <span aria-hidden="true">↗</span></a>
        </div>
        <div className="hero-art" aria-hidden="true"><Artwork variant="hero" /></div>
      </section>

      <div className="shop-grid">
        <section id="menu" className="menu">
          <div className="section-heading">
            <h2>Наше меню</h2>
            <span className="muted">{products.length} позиций</span>
          </div>
          <div className="category-tabs" role="group" aria-label="Категории меню">
            {categories.map(c => <button key={c.id} type="button" className={category === c.id ? 'tab active' : 'tab'}
              aria-pressed={category === c.id} onClick={() => setCategory(c.id)}>{c.label}</button>)}
          </div>
          {catalogLoading && <p role="status">Загружаем меню…</p>}
          {catalogError && <p role="alert" className="error">{catalogError} <button type="button" className="text-button" onClick={() => void loadCatalog()}>Повторить</button></p>}
          {!catalogLoading && !catalogError && visible.length === 0 && <p>В этой категории пока нет товаров.</p>}
          <div className="product-grid">
            {visible.map(p => <article key={p.id} className="product">
              <Artwork variant={p.slug} />
              <div className="product-content">
                <h3>{p.name}</h3>
                <p>{p.description}</p>
                <div className="product-footer">
                  <strong>{money(p.price_cents)}</strong>
                  <button type="button" className="add-button" aria-label={'Добавить ' + p.name}
                    disabled={busy || catalogLoading || (cart[p.id] ?? 0) >= 10 || quantity >= 30 || (!cart[p.id] && limitReached)}
                    onClick={() => changeQuantity(p, 1)}>＋</button>
                </div>
              </div>
            </article>)}
          </div>
        </section>

        <aside className="side">
          <section id="cart" className="panel">
            <div className="section-heading"><h2>Корзина</h2><span className="muted">{quantity} шт.</span></div>
            {lines.length === 0 ? <p className="empty">Добавьте что-нибудь из меню.</p> :
              <ul className="cart-list">{lines.map(p => <li key={p.id}>
                <div className="cart-row"><strong>{p.name}</strong><span>{money(p.price_cents * cart[p.id])}</span></div>
                <div className="stepper">
                  <button type="button" disabled={busy} aria-label={'Уменьшить ' + p.name} onClick={() => changeQuantity(p, -1)}>−</button>
                  <span>{cart[p.id]}</span>
                  <button type="button" disabled={busy || cart[p.id] >= 10 || quantity >= 30} aria-label={'Увеличить ' + p.name} onClick={() => changeQuantity(p, 1)}>+</button>
                </div>
              </li>)}</ul>}
            <div className="total"><span>Итого</span><strong>{money(total)}</strong></div>
            {cartError && <p role="alert" className="error">{cartError}</p>}
            {notice && <p role="status" className="success">{notice}</p>}
            {user
              ? <button className="primary wide" disabled={busy || !lines.length || catalogLoading} onClick={() => void checkout()}>{busy ? 'Подождите…' : 'Оформить заказ'}</button>
              : <a className="primary wide" href="#account">Войти для заказа</a>}
            <p className="fine-print">Учебный заказ — без оплаты.</p>
          </section>

          <section id="account" className="panel">
            <h2>Аккаунт</h2>
            {sessionLoading ? <p role="status">Проверяем сессию…</p> : user ? <>
              <p className="account-email">{user.email}</p>
              <button type="button" className="secondary wide" disabled={busy} onClick={() => void logout()}>Выйти</button>
            </> : <>
              <div className="category-tabs auth-tabs" role="group" aria-label="Режим авторизации">
                <button type="button" className={mode === 'login' ? 'tab active' : 'tab'} aria-pressed={mode === 'login'}
                  disabled={busy} onClick={() => {setMode('login'); setAccountError(''); setPassword('');}}>Вход</button>
                <button type="button" className={mode === 'register' ? 'tab active' : 'tab'} aria-pressed={mode === 'register'}
                  disabled={busy} onClick={() => {setMode('register'); setAccountError(''); setPassword('');}}>Регистрация</button>
              </div>
              <form onSubmit={authenticate}>
                <label htmlFor="email">Email</label>
                <input id="email" type="email" value={email} required maxLength={254} autoComplete="email" disabled={busy} onChange={e => setEmail(e.target.value)} />
                <label htmlFor="password">Пароль</label>
                <input id="password" type="password" value={password} required maxLength={72} autoComplete={mode === 'login' ? 'current-password' : 'new-password'} disabled={busy} onChange={e => setPassword(e.target.value)} />
                {mode === 'register' && <p className="fine-print">От 12 до 72 байт.</p>}
                <button type="submit" className="primary wide" disabled={busy}>{busy ? 'Подождите…' : mode === 'login' ? 'Войти' : 'Создать аккаунт'}</button>
              </form>
            </>}
            {accountError && <p role="alert" className="error">{accountError}</p>}
          </section>
        </aside>
      </div>

      {user && <section id="history" className="history panel">
        <div className="section-heading"><h2>Мои заказы</h2><button className="text-button" onClick={() => setHistoryVersion(v => v + 1)} disabled={busy || historyLoading}>Обновить</button></div>
        {historyLoading ? <p role="status">Загружаем историю…</p> : historyError ? <p role="alert" className="error">{historyError}</p> :
          orders.length === 0 ? <p className="empty">У вас пока нет заказов.</p> :
          <ul className="history-list">{orders.map(o => <li key={o.id}>
            <div className="cart-row"><strong>Заказ №{o.id}</strong><strong>{money(o.total_cents)}</strong></div>
            <p className="muted">{date(o.created_at)}</p>
            <ul>{o.items.map(i => <li key={i.product_id}>{i.name} × {i.quantity} · {money(i.unit_price_cents * i.quantity)}</li>)}</ul>
          </li>)}</ul>}
      </section>}
    </main>
    <footer className="shell footer"><span>Тёплый глоток</span><span>Учебная кофейня. Без реальных платежей.</span></footer>
  </>;
}

const root = document.getElementById('root');
if (!root) throw new Error('Missing root');
createRoot(root).render(<App />);
