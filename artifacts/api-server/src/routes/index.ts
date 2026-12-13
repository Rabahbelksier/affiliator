import { Router, type IRouter } from "express";
import healthRouter from "./health";
import v1ProxyRouter from "./v1Proxy";

const router: IRouter = Router();

router.use(healthRouter);
router.use(v1ProxyRouter);

export default router;
