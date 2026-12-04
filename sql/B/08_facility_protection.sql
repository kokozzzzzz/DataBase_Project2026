-- B①型号变更审批：数据库过程与状态机保护；事务由调用方管理。
USE charging_platform;
DELIMITER $$
CREATE TRIGGER b_change_review_guard BEFORE UPDATE ON equipment_change_request FOR EACH ROW
BEGIN
 IF OLD.state<>'PENDING' OR NEW.state NOT IN ('APPROVED','REJECTED')
    OR NEW.reviewer_id IS NULL OR NEW.reviewer_id=0 OR NEW.reviewer_id=OLD.requester_id
    OR NEW.reviewed_at IS NULL OR NEW.reviewed_at<OLD.requested_at THEN
   SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='B_INVALID_CHANGE_REVIEW';
 END IF;
 IF NEW.pile_id<>OLD.pile_id OR NEW.requester_id<>OLD.requester_id
    OR NEW.old_model<>OLD.old_model OR NEW.proposed_model<>OLD.proposed_model
    OR NEW.reason<>OLD.reason OR NEW.requested_at<>OLD.requested_at THEN
   SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='B_CHANGE_REQUEST_IMMUTABLE';
 END IF;
 IF NEW.state='APPROVED' AND NOT EXISTS(SELECT 1 FROM charging_pile WHERE pile_id=NEW.pile_id AND model=NEW.proposed_model) THEN
   SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='B_CHANGE_MODEL_NOT_APPLIED';
 END IF;
END$$
CREATE PROCEDURE sp_b_review_equipment_change(IN p_request BIGINT UNSIGNED,IN p_reviewer BIGINT UNSIGNED,IN p_approve BOOLEAN)
SQL SECURITY INVOKER MODIFIES SQL DATA
BEGIN
 DECLARE v_pile BIGINT UNSIGNED;
 DECLARE v_requester BIGINT UNSIGNED DEFAULT NULL;
 DECLARE v_old VARCHAR(64);
 DECLARE v_new VARCHAR(64);
 DECLARE v_current VARCHAR(64);
 DECLARE v_state VARCHAR(20);
 IF p_request IS NULL OR p_reviewer IS NULL OR p_reviewer=0 OR p_approve IS NULL OR p_approve NOT IN (0,1) THEN
  SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='B_INVALID_CHANGE_INPUT';
 END IF;
 SELECT pile_id,requester_id,old_model,proposed_model,state INTO v_pile,v_requester,v_old,v_new,v_state
 FROM equipment_change_request WHERE request_id=p_request FOR UPDATE;
 IF v_requester IS NULL THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='B_CHANGE_NOT_FOUND'; END IF;
 IF v_state<>'PENDING' THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='B_ALREADY_REVIEWED'; END IF;
 IF v_requester=p_reviewer THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='B_SELF_REVIEW'; END IF;
 SELECT model INTO v_current FROM charging_pile WHERE pile_id=v_pile FOR UPDATE;
 IF p_approve AND v_current<>v_old THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='B_STALE_MODEL'; END IF;
 IF p_approve THEN UPDATE charging_pile SET model=v_new WHERE pile_id=v_pile; END IF;
 UPDATE equipment_change_request SET state=IF(p_approve,'APPROVED','REJECTED'),reviewer_id=p_reviewer,reviewed_at=CURRENT_TIMESTAMP WHERE request_id=p_request;
END$$
DELIMITER ;
