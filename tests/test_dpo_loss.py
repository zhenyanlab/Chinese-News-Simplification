import math,unittest
from backend.dpo_gpu import margin_loss,torch

class DPO(unittest.TestCase):
    def test_reference_and_gradient(self):
        ref=torch.tensor([-4.,-8.])
        p=ref.clone().requires_grad_()
        loss,z=margin_loss(p,ref)
        self.assertAlmostEqual(loss.item(),math.log(2),places=6)
        self.assertEqual(z.item(),0.)
        loss.backward()
        self.assertLess(p.grad[0].item(),0.)
        self.assertGreater(p.grad[1].item(),0.)
        self.assertEqual(margin_loss(ref-3,ref)[1].item(),0.)

    def test_direction(self):
        ref=torch.tensor([-12.,-3.])
        good=margin_loss(torch.tensor([-11.,-4.]),ref)[0]
        bad=margin_loss(torch.tensor([-13.,-2.]),ref)[0]
        self.assertLess(good.item(),math.log(2))
        self.assertGreater(bad.item(),math.log(2))
