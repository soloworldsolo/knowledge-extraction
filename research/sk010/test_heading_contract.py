import unittest
from heading_contract import PrintedColumn as C, map_printed_columns
def item(idx,*heading,valid=True):
    return C(idx,heading,tuple(f"r-{idx}-{i}" for i in range(len(heading))),valid)

class TestRoleDesign(unittest.TestCase):
    def test_optional_reordered_roles(self):
        m,u=map_printed_columns([item(5,"Schedule No."),item(2,"Previous Year Amount"),item(0,"Account Code"),item(3,"Account Description"),item(1,"Current-period amount")])
        self.assertEqual([m[i][0] for i in (5,2,0,3,1)],["schedule_number","prior_amount","account_code","account_description","current_amount"])
        self.assertFalse(u)
    def test_hierarchy(self):
        m,u=map_printed_columns([item(1,"Budget estimates","Amount"),item(0,"Revised estimate"),item(2,"Actual expenditure","Amount"),item(3,"Balance","Opening"),item(4,"Closing Balance"),item(5,"Current Year","Amount")])
        self.assertEqual([m[i][0] for i in range(6)],["revised_estimate","budget_estimate","actual_expenditure","opening_balance","closing_balance","current_amount"])
        self.assertFalse(u)
    def test_debit_credit_and_cash_flow(self):
        m,u=map_printed_columns([item(1,"Credit"),item(0,"Voucher","Debit"),item(2,"Bank Book","Receipts"),item(3,"Payments")])
        self.assertEqual([m[i][0] for i in range(4)],["debit","credit","receipt","payment"])
        self.assertFalse(u)
    def test_route_conflicts_and_position_only(self):
        m,u=map_printed_columns([item(0,"Credit"),item(1,"Voucher","Credit"),item(2,"Budget estimates","Credit"),item(3,"Actual expenditure",valid=False),item(4,"Amount")])
        self.assertFalse(m)
        self.assertEqual(u[0],u[1]); self.assertEqual(u[3],"no_grounded_printed_path")
        self.assertEqual(u[2],u[4])
        with self.assertRaises(ValueError):map_printed_columns([item(0,"Account Code"),item(0,"Schedule No")])

if __name__=="__main__": unittest.main()
