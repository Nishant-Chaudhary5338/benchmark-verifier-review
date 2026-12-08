The `billing` package in `/app` has an import cycle: `billing.pricing` imports
`billing.invoices` to get the `Invoice` type, and `billing.invoices` imports
`billing.pricing` to price each line. It only works because of the import order
in `billing/__init__.py`, and it breaks our plugin loader, which loads modules
one at a time by file path.

Restructure the package so the dependencies go one way only:

    billing.models  <-  billing.pricing  <-  billing.invoices

`billing.models` must not import any other `billing` module, and `billing.pricing`
must not import `billing.invoices` in any form.

Keep the public interface exactly as it is today: everything importable from
`billing` (`Invoice`, `LineItem`, `price_line`, `build_invoice`, `invoice_total`)
must still be importable from `billing` with the same call signatures and the same
results. Existing callers also import `billing.invoices.Invoice`, so that name has
to keep working too.

You may add modules. Do not change the behaviour of any public function.
