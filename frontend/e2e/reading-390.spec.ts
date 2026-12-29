import { expect, test, type Page } from "@playwright/test";

const API = "http://localhost:8001/api/v1";

test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

async function expectFits(page: Page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(0);
  const small = await page.evaluate(() =>
    Array.from(document.querySelectorAll<HTMLElement>("main a[href], main button"))
      .map((node) => ({ text: (node.textContent ?? "").trim().slice(0, 40), box: node.getBoundingClientRect() }))
      .filter(({ box }) => box.width > 0 && (box.width < 43.5 || box.height < 43.5))
      .map(({ text }) => text),
  );
  expect(small, "alvos de toque menores que 44px").toEqual([]);
}

test("leitura em 390px: confirmação de idade, início, pista, resposta e evolução", async ({ page }) => {
  const login = await page.request.post(`${API}/auth/login`, { data: { email: "aluno@demo.com", password: "12345678" } });
  expect(login.ok()).toBeTruthy();

  await page.goto("/leitura");
  await page.getByRole("button", { name: /18 anos ou mais/ }).tap();
  await expect(page.getByRole("heading", { name: "Ler para entender" })).toBeVisible();
  await expectFits(page);
  await page.screenshot({ path: "test-results/leitura-inicio.png", fullPage: true });

  await page.getByRole("link", { name: /A promoção é mesmo vantajosa/ }).first().tap();
  await page.getByRole("button", { name: "Pedir uma pista" }).tap();
  await expect(page.getByText("Pista: Procure um prazo.")).toBeVisible();
  await page.getByRole("button", { name: "Só hoje" }).tap();
  await page.getByRole("button", { name: "Responder" }).tap();
  await expect(page.getByText("Isso mesmo.")).toBeVisible();
  await expectFits(page);
  await page.screenshot({ path: "test-results/leitura-missao.png", fullPage: true });

  await page.getByRole("link", { name: "Voltar para a Leitura" }).tap();
  await expect(page.getByText("Em prática")).toBeVisible();
});
