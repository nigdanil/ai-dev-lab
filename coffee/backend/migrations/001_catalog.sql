CREATE TABLE products (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    slug text NOT NULL UNIQUE,
    name text NOT NULL,
    category text NOT NULL CHECK (category IN ('coffee', 'dessert')),
    description text NOT NULL,
    price_cents integer NOT NULL CHECK (price_cents > 0),
    active boolean NOT NULL DEFAULT true
);

INSERT INTO products (slug, name, category, description, price_cents) VALUES
('espresso', 'Эспрессо', 'coffee', 'Насыщенный двойной эспрессо', 16000),
('cappuccino', 'Капучино', 'coffee', 'Эспрессо и молочная пенка', 24000),
('latte', 'Латте', 'coffee', 'Мягкий молочный кофе', 27000),
('flat-white', 'Флэт уайт', 'coffee', 'Двойной эспрессо с молоком', 29000),
('croissant', 'Круассан', 'dessert', 'Хрустящий сливочный круассан', 21000),
('cheesecake', 'Чизкейк', 'dessert', 'Нежный сливочный десерт', 34000);
