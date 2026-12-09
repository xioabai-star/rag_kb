def collect_reimbursement_info(


    current_info: dict,    #之前已经收集的信息
    new_info: dict,        #这一轮用户补充的新信息
) -> dict:
    """合并报销信息，并返回仍需补充的字段。"""
    # 每轮只合并本次提取到的有效值。例如只补充费用时，上一轮的城市仍在副本中。
    info = current_info.copy()
    for field, value in new_info.items():
        if value:
            info[field] = value

    required_fileds = {
        "city",
        "nightly_amount_fen",
        "check_in_date",
        "check_out_date",
        "reason",
    }

    missing_fields = []
    for field in required_fileds:
        if not info.get(field):
            missing_fields.append(field)

    return{
        "info": info,
        "missing_fields": missing_fields,
    }
