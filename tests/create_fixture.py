"""Helper script to generate the test fixture Excel file."""
import pandas as pd
from pathlib import Path

data = {
    "Azienda": ["Apple", "Microsoft", "Tesla", "FakeCompanyXYZ", "AMZN"],
    "Prezzo": ["328$", "98$", "18$", "11.8$", "106.37$"],
    "Data": ["21/03/2026", "21/03/2026", "20/02/2026", "19/02/2026", "18/02/2026"],
}

df = pd.DataFrame(data)
output = Path(__file__).parent / "fixtures" / "sample_input.xlsx"
df.to_excel(output, index=False)
print(f"Created {output}")
