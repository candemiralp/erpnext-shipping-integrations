# Addresses

Design: [ADR-006](../decisions.md#adr-006--shipment-extension-shipping-parcel-address-parsing-and-validation-story-04-2026-11-13).

Labels need the street, house number and addition separately. They come from *Address Line 1*, e.g.
`Kerkstraat 12-3`, `Rue Royale 12 bus 3`, `Platz der 17. Juni 2`. Text that can't be split with certainty is
refused, never guessed: the Shipment lists it as a problem.

Only NL, BE and DE addresses are accepted for now.

## Check for shipping

The **Check for shipping** button on the Address (Shipping roles; it needs write permission on the address):

1. It shows how the label will print the address: street, house number, addition and postcode, and every
   problem.
2. Correct or fill in *Street* and *House Number* (digits only; the rest goes in *House Number Addition*).
   When *Address Line 1* is only a street name, *Street* is filled in for you.
3. **Confirm** saves the split on the address (section *Street and House Number (Shipping)*).

A saved split wins over *Address Line 1*. Changing *Address Line 1* afterwards clears it.
