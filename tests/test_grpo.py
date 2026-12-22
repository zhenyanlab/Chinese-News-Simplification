import unittest
from backend.grpo_gpu import advantages,objective,torch,EPS

class TestGRPO(unittest.TestCase):
    def test_relative(self):
        a=advantages([[2,2,2,2],[-1,0,1,2],[9,10,11,12]])
        self.assertTrue(torch.equal(a[0],torch.zeros(4)))
        self.assertTrue(torch.allclose(a[1],a[2]))
        self.assertLess(a[1,0],0)
        self.assertGreater(a[1,-1],0)
        with self.assertRaises(ValueError):advantages([[1,float('nan'),2,3]])

    def test_gradient_mask(self):
        x=torch.zeros(2,2,requires_grad=True)
        loss,k,f=objective(x,x.detach(),x.detach(),torch.tensor([[1.],[-1.]]),torch.tensor([[1,0],[1,1]]))
        loss.backward()
        self.assertEqual(k.item(),0.)
        self.assertEqual(f.item(),0.)
        self.assertLess(x.grad[0,0],0)
        self.assertEqual(x.grad[0,1],0.)
        self.assertGreater(x.grad[1,0],0.)

    def test_clipped(self):
        old=torch.zeros(2,1)
        x=torch.tensor([[2.],[-2.]])
        advantage=torch.tensor([[1.],[-1.]])
        loss,_,frac=objective(x,old,x,advantage,torch.ones_like(old))
        self.assertAlmostEqual(loss.item(),-EPS,places=6)
        self.assertEqual(frac.item(),1.)
        self.assertGreater(objective(x,old,old,advantage,torch.ones_like(old))[1].item(),0.)
