export type User = { username: string; display_name: string; role: "manager" | "partner" | string };
export type LoginResponse = { token: string; user: User };
export type DashboardResponse = { stock_count: number; stock_purchase_total?: number; expense_total?: number; vehicles?: Array<Record<string, unknown>>; role: string };
export type Vehicle = { id: number; plate: string; brand: string; model: string; trim?: string; model_year?: number; status: string; listing_price?: number; purchase_price?: number };
declare const process: { env: { EXPO_PUBLIC_API_BASE_URL?: string } };
const API_BASE_URL = (process.env.EXPO_PUBLIC_API_BASE_URL ?? "https://koklu-motors-cloud.onrender.com").replace(/\/$/, "");
async function request<T>(path: string, token?: string, init: RequestInit = {}): Promise<T> {
 const response = await fetch(`${API_BASE_URL}${path}`, { ...init, headers: { Accept:"application/json", ...(init.body?{"Content-Type":"application/json"}:{}), ...(token?{Authorization:`Bearer ${token}`}:{}), ...init.headers } });
 const payload = await response.json().catch(()=>null);
 if (!response.ok) throw new Error(payload && typeof payload.detail==="string" ? payload.detail : `İstek başarısız oldu (HTTP ${response.status}).`);
 return payload as T;
}
export function login(username:string,password:string){return request<LoginResponse>("/api/login",undefined,{method:"POST",body:JSON.stringify({username:username.trim(),password})});}
export function getMe(token:string){return request<User>("/api/me",token);}
export function getDashboard(token:string){return request<DashboardResponse>("/api/dashboard",token);}
export function getVehicles(token:string){return request<Vehicle[]>("/api/vehicles",token);}
export function createVehicle(token:string,body:{plate:string;brand:string;model:string;trim:string;model_year:number|null;transmission:string;color:string;fuel_type:string;purchase_price:number;listing_price:number;purchase_date:string;notes:string}){return request<{ok:boolean;id:number;plate:string}>("/api/vehicles",token,{method:"POST",body:JSON.stringify(body)});}
export function updateVehicle(token:string,id:number,body:{plate:string;brand:string;model:string;trim:string;model_year:number|null;transmission:string;color:string;fuel_type:string;purchase_date:string;notes:string}){return request<{ok:boolean;id:number;plate:string}>(`/api/vehicles/${id}`,token,{method:"PUT",body:JSON.stringify(body)});}
export type ExpenseRecord={id:number;vehicle_id:number|null;expense_type:string;amount:number|string;payer:string;payment_method:string;expense_date:string;description:string;plate?:string|null};
export function getExpenses(token:string){return request<ExpenseRecord[]>("/api/expenses",token);}
export function createExpense(token:string,body:{vehicle_id:number|null;expense_type:string;amount:number;payer:string;payment_method:string;expense_date:string;description:string}){return request<{ok:boolean;id:number}>("/api/expenses",token,{method:"POST",body:JSON.stringify(body)});}
export function updateExpense(token:string,id:number,body:{vehicle_id:number|null;expense_type:string;amount:number;payer:string;payment_method:string;expense_date:string;description:string}){return request<{ok:boolean;id:number}>(`/api/expenses/${id}`,token,{method:"PUT",body:JSON.stringify(body)});}
export function deleteExpense(token:string,id:number){return request<{ok:boolean;id:number}>(`/api/expenses/${id}`,token,{method:"DELETE"});}

export function sellVehicle(token:string,vehicleId:number,body:{sale_price:number;sale_date:string;buyer_info:string}) {
 return request<{ok:boolean;id:number;status:string}>(`/api/vehicles/${vehicleId}/sale`,token,{method:"PATCH",body:JSON.stringify(body)});
}


export type PartnerLedgerSummary = { username:string; display_name:string; balance:number|string; transaction_count:number };
export type LedgerTransaction = { id:number; direction:string; amount:number|string; account?:string; transaction_date?:string; txn_date?:string; description?:string };
export type CompanyLedgerResponse = { transactions:LedgerTransaction[]; balances:Array<{account:string;balance:number|string}> };
export function getPartnerLedgers(token:string){return request<PartnerLedgerSummary[]>("/api/accounting/partners",token);}
export function getPartnerLedger(token:string,username:string){return request<LedgerTransaction[]>(`/api/accounting/partners/${encodeURIComponent(username)}`,token);}
export function getCompanyLedger(token:string){return request<CompanyLedgerResponse>("/api/accounting/company",token);}
export function addPartnerTransaction(token:string,body:{partner_username:string;direction:string;amount:number;account:string;txn_date:string;description:string}){return request<{ok:boolean;id:number}>("/api/accounting/partners",token,{method:"POST",body:JSON.stringify(body)});}
export function addCompanyTransaction(token:string,body:{direction:string;account:string;amount:number;txn_date:string;description:string}){return request<{ok:boolean;id:number}>("/api/accounting/company",token,{method:"POST",body:JSON.stringify(body)});}


export type LoanRecord={id:number;borrower_type:string;borrower:string;lender:string;principal:number|string;interest_rate:number|string;total_interest?:number|string;total_repayment?:number|string;installment_amount?:number|string;term_months:number;payment_frequency:string;first_payment_date?:string;fees:number|string;purpose?:string};
export type CardRecord={id:number;card_type:string;owner:string;bank:string;card_name:string;credit_limit:number|string;statement_day:number;due_day:number;spent:number|string;paid:number|string;active:boolean};
export function getLoans(token:string){return request<LoanRecord[]>("/api/loans",token);}
export function createLoan(token:string,body:Record<string,unknown>){return request<{ok:boolean;id:number}>("/api/loans",token,{method:"POST",body:JSON.stringify(body)});}
export function getCards(token:string){return request<CardRecord[]>("/api/cards",token);}
export function createCard(token:string,body:Record<string,unknown>){return request<{ok:boolean;id:number}>("/api/cards",token,{method:"POST",body:JSON.stringify(body)});}
export function addCardExpense(token:string,id:number,body:Record<string,unknown>){return request<{ok:boolean;id:number}>(`/api/cards/${id}/expenses`,token,{method:"POST",body:JSON.stringify(body)});}
export function addCardPayment(token:string,id:number,body:Record<string,unknown>){return request<{ok:boolean;id:number}>(`/api/cards/${id}/payments`,token,{method:"POST",body:JSON.stringify(body)});}

export function getVehicleDetail(token:string,id:number){return request<{vehicle:Record<string,any>;expenses:Array<Record<string,any>>;expense_total?:number}>(`/api/vehicles/${id}`,token);}
export function getVehicleProfile(token:string,id:number){return request<Record<string,any>>(`/api/vehicles/${id}/profile`,token);}
export function saveVehicleProfileApi(token:string,id:number,body:Record<string,unknown>){return request<{ok:boolean}>(`/api/vehicles/${id}/profile`,token,{method:"PUT",body:JSON.stringify(body)});}

export type InsuranceRecord={id:number;vehicle_id:number;plate:string;start_date:string;end_date:string;amount:number|string;payer:string};
export type InspectionRecord={id:number;vehicle_id:number;plate:string;inspection_date:string;next_due_date:string;amount:number|string;payer:string;notes?:string};
export function getInsurance(token:string){return request<InsuranceRecord[]>("/api/insurance",token);}
export function createInsurance(token:string,body:Record<string,unknown>){return request<{ok:boolean;id:number}>("/api/insurance",token,{method:"POST",body:JSON.stringify(body)});}
export function getInspections(token:string){return request<InspectionRecord[]>("/api/inspections",token);}
export function createInspection(token:string,body:Record<string,unknown>){return request<{ok:boolean;id:number}>("/api/inspections",token,{method:"POST",body:JSON.stringify(body)});}

export type CardActivityResponse={expenses:Array<{id:number;expense_type:string;expense_scope:string;amount:number|string;expense_date:string;description?:string}>;payments:Array<{id:number;amount:number|string;payment_date:string;account:string;description?:string}>};
export function getCardActivity(token:string,id:number){return request<CardActivityResponse>(`/api/cards/${id}/activity`,token);}
