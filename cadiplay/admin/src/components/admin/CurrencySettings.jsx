'use client';

// Settings → Currency.
//
// The platform runs on one currency, USDT: balances, bets, bonuses, commission
// and agent credit. UPI / bank / e-wallet requests still move rupees, so each
// one also stores the rupee figure worked out at the rate below at the moment
// the player raised it. Changing the rate affects new requests only: a pending
// deposit or withdrawal keeps the rupees and rate shown on it in the queue.
//
// Saved through PUT /api/v1/admin/currency (validated server-side); the player
// site reads the same values from the public GET /api/v1/currency.

import { useEffect, useState } from 'react';
import { Save } from 'lucide-react';
import Swal from 'sweetalert2';
import { adminApi } from '@/services/adminApi';
import { Button, Card, ErrorState, Field, Input, fiatInr, useAdminData } from '@/components/admin/AdminShell';

const toForm = (c) => ({
  rate: String(c?.rate ?? ''),
  minDeposit: String(c?.minDeposit ?? ''),
  minWithdrawal: String(c?.minWithdrawal ?? ''),
  upiDailyWithdrawalLimit: String(c?.upiDailyWithdrawalLimit ?? ''),
  quickAmounts: (c?.quickAmounts ?? []).join(', '),
});

export function CurrencyPanel() {
  const { data, loading, error, reload } = useAdminData('/api/v1/admin/currency');
  const [form, setForm] = useState(toForm(null));
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (data) setForm(toForm(data));
  }, [data]);

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));
  const rate = Number(form.rate) || 0;

  const save = async () => {
    setSaving(true);
    try {
      await adminApi('/api/v1/admin/currency', {
        method: 'PUT',
        body: JSON.stringify({
          rate: form.rate,
          minDeposit: form.minDeposit,
          minWithdrawal: form.minWithdrawal,
          upiDailyWithdrawalLimit: form.upiDailyWithdrawalLimit,
          quickAmounts: form.quickAmounts,
        }),
      });
      await reload();
      Swal.fire({ icon: 'success', title: 'Currency settings saved', timer: 1500, showConfirmButton: false });
    } catch (e) {
      Swal.fire({ icon: 'error', title: 'Not saved', text: e instanceof Error ? e.message : String(e) });
    } finally {
      setSaving(false);
    }
  };

  if (error) return <ErrorState message={error} onRetry={reload} />;

  return (
    <Card className="p-6">
      <h2 className="text-lg font-semibold text-white">Platform currency: {data?.currency ?? 'USDT'}</h2>
      <p className="mt-1 text-sm text-slate-400">
        Every amount on the platform is in {data?.currency ?? 'USDT'}. UPI and bank requests also record
        the rupees at the rate below, fixed when the player submits; a new rate applies to new requests only.
      </p>

      <div className="mt-6 grid gap-4 sm:grid-cols-2">
        <Field
          label={`Rate (₹ per 1 ${data?.currency ?? 'USDT'})`}
          hint={rate > 0 ? `10 USDT = ${fiatInr(10 * rate)}` : 'Rupees per 1 USDT, e.g. 100'}
        >
          <Input type="number" min="0" step="0.01" value={form.rate} onChange={set('rate')} disabled={loading} />
        </Field>
        <Field label="Minimum deposit (USDT)">
          <Input type="number" min="0" step="0.01" value={form.minDeposit} onChange={set('minDeposit')} disabled={loading} />
        </Field>
        <Field label="Minimum withdrawal (USDT)">
          <Input type="number" min="0" step="0.01" value={form.minWithdrawal} onChange={set('minWithdrawal')} disabled={loading} />
        </Field>
        <Field
          label="UPI daily withdrawal limit (USDT)"
          hint={rate > 0 && Number(form.upiDailyWithdrawalLimit) > 0
            ? `≈ ${fiatInr(Number(form.upiDailyWithdrawalLimit) * rate)} per player per day`
            : undefined}
        >
          <Input
            type="number"
            min="0"
            step="0.01"
            value={form.upiDailyWithdrawalLimit}
            onChange={set('upiDailyWithdrawalLimit')}
            disabled={loading}
          />
        </Field>
        <Field label="Deposit quick amounts (USDT)" hint="Comma separated, up to 8" className="sm:col-span-2">
          <Input value={form.quickAmounts} onChange={set('quickAmounts')} placeholder="5, 10, 25, 50, 100" disabled={loading} />
        </Field>
      </div>

      <div className="mt-6 flex justify-end">
        <Button icon={Save} busy={saving} disabled={loading} onClick={save}>
          Save
        </Button>
      </div>
    </Card>
  );
}
