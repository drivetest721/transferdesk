import { test, expect } from '@playwright/test';

test('test', async ({ page }) => {
  await page.goto('https://accounts.intuit.com/app/sign-in?redirect_uri=https%3A%2F%2Fdeveloper.intuit.com%2Fapp%2Fdeveloper%2Fplayground&single_sign_on=false&app_group=ExternalDeveloperPortal&asset_alias=Intuit.devx.devx&partner_uid_button=google&appfabric=true');
  await page.getByTestId('UsernamePasswordSignInUserIdInput').click();
  await page.getByTestId('UsernamePasswordSignInUserIdInput').click();
  await page.getByTestId('UsernamePasswordSignInUserIdInput').fill('developerteam@accountprism.com');
  await page.getByTestId('UsernamePasswordSignInPasswordInput').click();
  await page.getByTestId('UsernamePasswordSignInPasswordInput').fill('Real_test@2026');
  await page.getByTestId('UsernamePasswordSignInShowHidePassword').click();
  await page.getByTestId('UsernamePasswordSignInSubmitButton').click();
  await page.getByTestId('challengePickerOption_SMS_OTP').click();
  await page.getByTestId('VerifyOtpInput').fill('027394');
  await page.getByTestId('VerifyOtpInput').press('Enter');
  await page.getByRole('combobox', { name: 'Select workspace' }).click();
  await page.getByRole('option', { name: 'Accu Bank' }).click();
  await page.getByRole('combobox', { name: 'Select app' }).click();
  await page.getByText('Accu Dev (Sandbox)').click();
  await page.getByRole('checkbox', { name: 'com.intuit.quickbooks.accounting' }).check();
  await page.getByRole('checkbox', { name: 'com.intuit.quickbooks.payment' }).check();
  await page.getByRole('button', { name: 'Get authorization code' }).click();
  await page.goto('https://developer.intuit.com/v2/OAuth2Playground/RedirectUrl?code=XAB11796104971aXbmWmRgctNXNeQNrrjfQIseFtz5nMLuDjLf&state=PlaygroundAuth&realmId=9341458785146644');
  await page.getByRole('button', { name: 'Get tokens' }).click();
});